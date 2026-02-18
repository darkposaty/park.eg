# 🍽️ AI Menu Extractor & Visualizer

A modern web application that extracts product names, prices, and fetches relevant images from restaurant menu images using OCR and Google Images scraping.

## ✨ Features

- **📸 Image Upload**: Drag & drop or click to upload menu images
- **🔍 OCR Extraction**: Automatic text extraction from images using EasyOCR
- **💰 Price Detection**: Intelligent parsing of product names and prices
- **🖼️ Image Fetching**: Automatic Google Images scraping for product visuals
- **📱 Responsive UI**: Modern, clean interface with dark mode
- **📊 Statistics**: Shows product count, total cost, and average price
- **⬇️ JSON Export**: Download extracted data as structured JSON
- **🌍 Multi-language**: Supports Arabic and English text
- **⚡ Fast Processing**: Optimized OCR and image fetching

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.8 or higher
- pip (Python package manager)

### 2. Setup Virtual Environment

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

**Note**: First installation may take a few minutes as it downloads OCR models (~100MB)

### 4. Run the Application

```bash
python app.py
```

Or manually:
```bash
uvicorn app:app --reload
```

### 5. Open in Browser

Navigate to: **http://localhost:8000**

## 📋 Usage Guide

### Basic Workflow

1. **Upload Menu Image**
   - Drag and drop a menu image, or click to browse
   - Supports: JPEG, PNG, WebP (max 10MB)

2. **Wait for Analysis**
   - OCR extracts text from the image
   - Products are parsed for name and price
   - Images are fetched from Google Images
   - This typically takes 20-60 seconds on first run

3. **View Results**
   - See all extracted products as visual cards
   - Each card shows product image, name, and price
   - Statistics panel shows count, total cost, and average price

4. **Download Data**
   - Click "Download JSON" to export results
   - File contains all product details with timestamps

5. **Analyze Another**
   - Click "Analyze Another Menu" to upload a new image

## 📁 File Structure

```
project/
├── app.py                 # Complete application in single file
├── requirements.txt       # Python dependencies
└── README.md             # This file
```

## 🏗️ Technical Architecture

### Backend
- **Framework**: FastAPI (high-performance Python web framework)
- **OCR**: EasyOCR (supports Arabic & English)
- **Image Scraping**: Requests + BeautifulSoup4
- **Image Processing**: Pillow

### Frontend
- **HTML5**: Semantic structure
- **CSS3**: Modern styling with animations
- **JavaScript**: Vanilla JS, no frameworks unnecessary

### Key Endpoints

- `GET /` - Serve frontend interface
- `POST /analyze-menu` - Main processing endpoint
  - Input: Image file
  - Output: JSON with products, prices, images

## 🔧 API Details

### POST /analyze-menu

**Request:**
```
Content-Type: multipart/form-data
Body: 
  - file: [image file]
```

**Response (Success):**
```json
{
  "success": true,
  "products": [
    {
      "name": "Chicken Burger",
      "price": 120,
      "currency": "EGP",
      "image": "https://..."
    },
    {
      "name": "Falafel Wrap",
      "price": 85,
      "currency": "EGP",
      "image": "https://..."
    }
  ],
  "count": 2,
  "extracted_at": "2024-02-17T10:30:45.123456"
}
```

**Response (Error):**
```json
{
  "success": false,
  "error": "No products could be extracted. Please ensure the menu image is clear.",
  "raw_text": "..."
}
```

## 🎨 UI Features

### Upload Section
- Drag & drop area with visual feedback
- File validation with helpful error messages
- Professional styling with animations

### Product Cards
- High-quality image display
- Product name with text wrapping
- Large, prominent price display
- Hover animations for interactivity
- Responsive grid layout

### Statistics Panel
- Product count
- Total cost calculation
- Average price calculation
- Real-time updates

### Dark Mode
- System-preferred dark theme
- Professional color scheme
- Optimized for eye comfort

## 🔍 How It Works

### OCR Process
1. Image is resized for faster processing (max 2000px)
2. EasyOCR reads both English and Arabic text
3. Only high-confidence results (>30%) are kept
4. Text is organized by lines

### Product Parsing
1. Text is split by lines
2. Regex patterns identify product-price combinations
3. Price validation checks range (5-5000 EGP)
4. Duplicate prevention through deduplication
5. Arabic text is handled automatically

### Image Fetching
1. Product name is used as search query
2. Google Images search is performed
3. HTML is parsed for image URLs
4. Images are verified for accessibility
5. Placeholder used if no image found
6. User-Agent headers prevent blocking

## ⚙️ Configuration

### Performance Tuning

**For faster OCR (less accurate):**
```python
# In app.py, modify OCR reader
ocr_reader = easyocr.Reader(['en', 'ar'], gpu=False, model_storage_directory='./models')
```

**Enable GPU acceleration (if available):**
```python
# Change gpu=False to gpu=True in get_ocr_reader()
ocr_reader = easyocr.Reader(['en', 'ar'], gpu=True)
```

### Image Scraping Customization

Modify `USER_AGENTS` list in app.py to add more user agents for better scraping reliability.

## 🐛 Troubleshooting

### "ModuleNotFoundError" when running
```bash
# Ensure virtual environment is activated, then reinstall
pip install -r requirements.txt
```

### OCR is slow on first run
- First run downloads ~100MB of model files
- Subsequent runs use cached models
- Enable GPU if available for 10-50x speedup

### No products extracted
- Ensure image quality is good
- Menu should have clear text
- Image contrast should be high
- Try different image angles

### Images not loading
- Check internet connection
- Google Images might temporarily block requests
- Placeholder images will be used as fallback
- Increase request timeout if needed

### Port 8000 is already in use
```bash
# Use different port
uvicorn app:app --port 8001 --reload
```

## 📦 Dependencies

| Package | Purpose |
|---------|---------|
| FastAPI | Web framework |
| Uvicorn | ASGI server |
| EasyOCR | Text extraction |
| Torch | ML framework (required by EasyOCR) |
| TorchVision | Computer vision (required by EasyOCR) |
| Requests | HTTP client for scraping |
| BeautifulSoup4 | HTML parsing |
| Pillow | Image processing |
| Python-multipart | Form data handling |

## 🚀 Deployment

### Local Development
```bash
python app.py
```

### Production with Gunicorn (Linux/macOS)
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8000 app:app
```

### Docker (if needed)
Create `Dockerfile`:
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app.py .
CMD ["uvicorn", "app:app", "--host", "0.0.0.0"]
```

Build and run:
```bash
docker build -t menu-extractor .
docker run -p 8000:8000 menu-extractor
```

## 🔐 Security Notes

- File size limited to 10MB to prevent abuse
- Only image files are accepted
- Requests include proper User-Agent headers
- No sensitive data stored or logged
- Image URLs are from public Google sources
- No authentication required (local use)

## 📊 Example Output

**Uploaded Image**: Restaurant menu with items and prices

**Extracted JSON:**
```json
{
  "timestamp": "2024-02-17T10:30:45.123456",
  "totalProducts": 5,
  "products": [
    {
      "name": "Grilled Chicken Breast",
      "price": 150,
      "currency": "EGP",
      "image": "https://example.com/chicken.jpg"
    },
    {
      "name": "Caesar Salad",
      "price": 95,
      "currency": "EGP",
      "image": "https://example.com/salad.jpg"
    },
    {
      "name": "Mixed Grilled Vegetables",
      "price": 110,
      "currency": "EGP",
      "image": "https://example.com/veggies.jpg"
    },
    {
      "name": "Chocolate Cake",
      "price": 65,
      "currency": "EGP",
      "image": "https://example.com/cake.jpg"
    },
    {
      "name": "Fresh Orange Juice",
      "price": 40,
      "currency": "EGP",
      "image": "https://example.com/juice.jpg"
    }
  ]
}
```

## 🎯 Future Enhancements

Possible improvements for future versions:
- [ ] Pinterest image integration
- [ ] Multiple currency support
- [ ] Category detection for products
- [ ] User authentication & history
- [ ] Batch menu processing
- [ ] Rest API documentation (Swagger UI)
- [ ] Advanced image filtering
- [ ] Price comparison features
- [ ] Export to CSV/Excel
- [ ] Mobile app

## 📝 License

This project is open-source and available for educational and commercial use.

## 🤝 Contributing

Contributions are welcome! Feel free to fork and submit pull requests.

## 📧 Support

For issues or questions, please check the troubleshooting section or create an issue.

---

**Made with ❤️ for restaurant menu digitization**
