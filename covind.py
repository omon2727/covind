import pickle
import requests
import time
import json
import re
from bs4 import BeautifulSoup
from fake_useragent import UserAgent


# ====================== УТИЛИТЫ ======================
def wright_pickle(file_name, data):
    with open(f'{file_name}.pickle', 'wb') as f:
        pickle.dump(data, f)


def read_pickle(file_name):
    try:
        with open(f'{file_name}.pickle', 'rb') as f:
            return pickle.load(f)
    except:
        return 0


def request_get(url, session):
    print(f"    [GET] → {url}")
    r = session.get(url)
    print(f"    [GET] ← {r.status_code}")
    return r.text


def request_post(url, session, data):
    print(f"    [POST] → page={data.get('page')}")
    r = session.post(url, data=data)
    print(f"    [POST] ← {r.status_code}")
    return r.text


# ====================== ПАРСИНГ ======================

def get_brands(url, session):
    html = request_get(url, session)
    soup = BeautifulSoup(html, 'html.parser')
    brand_links = soup.find_all('a', href=lambda x: x and '/brand/' in x)
    
    result = []
    seen = set()
    for a in brand_links:
        name_tag = a.find('span', class_='title')
        brand_name = name_tag.get_text().strip() if name_tag else a.get_text().strip()
        brand_url = a.get('href')
        if not brand_url.startswith('http'):
            brand_url = 'https://www.covind.it' + brand_url
        if brand_url not in seen:
            seen.add(brand_url)
            result.append({"brand_name": brand_name, "brand_url": brand_url})
    return result


def get_models_from_brand(brand_url, session):
    html = request_get(brand_url, session)
    soup = BeautifulSoup(html, 'html.parser')
    product_items = soup.find_all('div', class_=lambda x: x and 'product-item' in str(x))
    print(f"    Найдено моделей: {len(product_items)}")
    
    models = []
    for item in product_items:
        a_tag = item.find('a', class_='item-title')
        if a_tag:
            model_name = a_tag.get_text().strip()
            model_url = a_tag.get('href')
            if not model_url.startswith('http'):
                model_url = 'https://www.covind.it' + model_url
            models.append({"model_name": model_name, "model_url": model_url})
    return models


def get_products_from_model(model_url, session):
    """Собирает все запчасти модели"""
    products = []
    seen_urls = set()
    ajax_url = "https://www.covind.it/template/ajax/is-vehicle.php"

    # GET первая страница
    html = request_get(model_url, session)
    soup = BeautifulSoup(html, 'html.parser')

    vehicle_id = None
    match = re.search(r'vehicle_id["\']?\s*[:=]\s*["\']?(\d+)', html)
    if match:
        vehicle_id = match.group(1)

    # Парсинг GET
    for item in soup.find_all('div', class_=lambda x: x and 'product-item' in str(x)):
        a_tag = item.find('a', class_='item-title') or item.find('a', href=lambda h: h and '/product/' in str(h))
        if a_tag:
            product_url = a_tag.get('href')
            if not product_url.startswith('http'):
                product_url = 'https://www.covind.it' + product_url
            if product_url in seen_urls: continue
            seen_urls.add(product_url)

            product_name = a_tag.get_text().strip()
            price_block = item.find('div', class_='item-price')
            article = price_block.find('strong').get_text().strip() if price_block and price_block.find('strong') else None

            products.append({
                "product_name": product_name,
                "product_url": product_url,
                "article": article,
                "image_urls": []   # добавляем поле для картинок
            })

    # POST страницы
    if vehicle_id:
        page = 1
        while page <= 30:
            post_data = {"vehicle_id": vehicle_id, "product_family": "", "page": str(page), "language": "ru"}
            current_html = request_post(ajax_url, session, post_data)

            soup_page = BeautifulSoup(current_html, 'html.parser')
            items = soup_page.find_all('div', class_=lambda x: x and 'product-item' in str(x))

            if not items:
                break

            for item in items:
                a_tag = item.find('a', class_='item-title') or item.find('a', href=lambda h: h and '/product/' in str(h))
                if a_tag:
                    product_url = a_tag.get('href')
                    if not product_url.startswith('http'):
                        product_url = 'https://www.covind.it' + product_url
                    if product_url in seen_urls: continue
                    seen_urls.add(product_url)

                    product_name = a_tag.get_text().strip()
                    price_block = item.find('div', class_='item-price')
                    article = price_block.find('strong').get_text().strip() if price_block and price_block.find('strong') else None

                    products.append({
                        "product_name": product_name,
                        "product_url": product_url,
                        "article": article,
                        "image_urls": []
                    })

            page += 1
            time.sleep(0.6)

    print(f"    ИТОГО товаров: {len(products)}")
    return products


def get_product_details(product_url, session):
    """Собирает изображения из карточки товара (улучшенная версия)"""
    html = request_get(product_url, session)
    soup = BeautifulSoup(html, 'html.parser')

    image_urls = []

    # 1. Основной блок галереи
    gallery = soup.find('div', id='srpgs-thumbs-gallery')
    if gallery:
        for img in gallery.find_all('img'):
            src = img.get('src') or img.get('data-src')
            if src and 'empty.png' not in src:
                if not src.startswith('http'):
                    src = 'https://www.covind.it' + src
                if src not in image_urls:
                    image_urls.append(src)

    # 2. Альтернативный поиск всех больших изображений
    if len(image_urls) < 2:
        for img in soup.find_all('img'):
            src = img.get('src') or img.get('data-src')
            if src and '/upload/image/' in src and 'empty.png' not in src:
                if not src.startswith('http'):
                    src = 'https://www.covind.it' + src
                if src not in image_urls:
                    image_urls.append(src)

    # 3. Поиск в скриптах (на случай динамической подгрузки)
    if len(image_urls) < 2:
        scripts = soup.find_all('script')
        for script in scripts:
            if script.string and '/upload/image/' in script.string:
                matches = re.findall(r'["\'](/upload/image/[^"\']+\.jpg)["\']', script.string)
                for m in matches:
                    full_url = 'https://www.covind.it' + m
                    if full_url not in image_urls:
                        image_urls.append(full_url)

    print(f"        Найдено изображений: {len(image_urls)}")

    return {
        "source_url": product_url,
        "image_urls": image_urls
    }

# ====================== ГЛАВНАЯ ФУНКЦИЯ ======================
def main():
    ua = UserAgent()
    headers = {
        'User-Agent': ua.random,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    session = requests.Session()
    session.headers.update(headers)

    root_url = "https://www.covind.it/ru/"

    # Загрузка брендов
    try:
        with open('brands.json', 'r', encoding='utf-8') as f:
            brands = json.load(f)
        print(f"✅ Загружено {len(brands)} брендов\n")
    except:
        print("Собираем бренды...")
        brands = get_brands(root_url, session)
        with open('brands.json', 'w', encoding='utf-8') as f:
            json.dump(brands, f, ensure_ascii=False, indent=4)

    start_i = read_pickle('index_brand')
    if start_i >= len(brands):
        start_i = 0
        wright_pickle('index_brand', 0)

    all_data = []

    for i in range(start_i, len(brands)):
        brand = brands[i]
        print(f"\n{'='*90}")
        print(f"🔄 БРЕНД [{i+1}/{len(brands)}]: {brand['brand_name']}")
        print(f"{'='*90}")

        try:
            models = get_models_from_brand(brand['brand_url'], session)
            brand_data = {"brand_name": brand['brand_name'], "brand_url": brand['brand_url'], "models": []}

            start_j = read_pickle('index_model')

            for j in range(start_j, len(models)):
                model = models[j]
                print(f"  ├─ Модель [{j+1}/{len(models)}]: {model['model_name']}")

                try:
                    products_list = get_products_from_model(model['model_url'], session)

                    # === Сбор изображений для каждого товара ===
                    for prod in products_list:
                        print(f"      → Карточка: {prod['product_name'][:60]}...")
                        details = get_product_details(prod['product_url'], session)
                        prod['image_urls'] = details['image_urls']
                        time.sleep(0.5)  # пауза между карточками

                    brand_data['models'].append({
                        "model_name": model['model_name'],
                        "model_url": model['model_url'],
                        "products": products_list
                    })

                    wright_pickle('index_model', j + 1)

                    with open('full_catalog_with_images.json', 'w', encoding='utf-8') as f:
                        json.dump(all_data + [brand_data], f, ensure_ascii=False, indent=4)

                    print(f"        ✅ Модель сохранена ({len(products_list)} товаров)\n")

                except Exception as e:
                    print(f"        ❌ Ошибка модели: {e}")
                    continue

                time.sleep(0.7)

            all_data.append(brand_data)
            wright_pickle('index_brand', i + 1)
            wright_pickle('index_model', 0)

        except Exception as e:
            print(f"❌ Ошибка бренда: {e}")
            continue

    print("\n🎉 ПАРСИНГ ЗАВЕРШЁН!")
    print("Данные с изображениями сохранены в full_catalog_with_images.json")


if __name__ == "__main__":
    main()