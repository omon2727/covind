import json
import pandas as pd
from pathlib import Path

# ====================== НАСТРОЙКИ ======================
input_file = 'full_catalog_with_images.json'
output_file = 'covind_catalog_wide.xlsx'

# Максимальное количество изображений на одну запчасть (можно увеличить)
max_images = 5

# ====================== ОСНОВНОЙ КОД ======================
print("Загружаем JSON файл...")

with open(input_file, 'r', encoding='utf-8') as f:
    data = json.load(f)

records = []

print("Преобразуем данные в широкий формат...")

for brand in data:
    brand_name = brand.get('brand_name', '')
    
    for model in brand.get('models', []):
        model_name = model.get('model_name', '')
        
        for product in model.get('products', []):
            row = {
                'Brand': brand_name,
                'Model': model_name,
                'Product_Name': product.get('product_name', ''),
                'Article': product.get('article', ''),
            }
            
            image_urls = product.get('image_urls', [])
            
            # Добавляем изображения в отдельные столбцы
            for i in range(max_images):
                col_name = f'Image_URL_{i+1}'
                if i < len(image_urls):
                    row[col_name] = image_urls[i]
                else:
                    row[col_name] = ''
            
            records.append(row)

# Создаём DataFrame
df = pd.DataFrame(records)

# Сохраняем в Excel
df.to_excel(output_file, index=False)

# Настраиваем ширину колонок
with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
    df.to_excel(writer, index=False, sheet_name='Catalog')
    worksheet = writer.sheets['Catalog']
    
    # Автоширина колонок
    for idx, col in enumerate(df.columns):
        max_length = max(df[col].astype(str).map(len).max(), len(col)) + 2
        worksheet.column_dimensions[chr(65 + idx)].width = max_length if max_length < 100 else 100

print(f"\n✅ Готово!")
print(f"Файл сохранён: {output_file}")
print(f"Всего запчастей: {len(df)}")
print(f"Максимум изображений в строке: {max_images}")