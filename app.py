r"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║                 AI Menu Extractor & Visualizer                                ║
║          Extract products and prices from restaurant menu images              ║
║                    Optimized - Lightweight v2.1                               ║
╚═══════════════════════════════════════════════════════════════════════════════╝

INSTALLATION & SETUP:
=====================
1. Install Python 3.9+
2. Create a virtual environment:
   - Windows: python -m venv venv && venv\Scripts\activate
   - Linux/Mac: python3 -m venv venv && source venv/bin/activate

3. Install dependencies:
   pip install -r requirements.txt

4. Run the application:
   python app.py

5. Open in browser:
   http://localhost:8000
"""

import os
import re
import json
import tempfile
import warnings
from io import BytesIO
from typing import List, Dict, Tuple
from datetime import datetime

# Suppress warnings
warnings.filterwarnings('ignore', category=UserWarning)
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'

# Core dependencies
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

# OCR & Image Processing
import easyocr
from PIL import Image
import numpy as np

# OpenRouter API (Arcee AI)
from openai import OpenAI

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(title="AI Menu Extractor", version="2.2.0")
ocr_reader = None

# OpenRouter API Setup
OPENROUTER_API_KEY = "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"
OPENROUTER_MODEL = "arcee-ai/trinity-large-preview:free"  # Arcee AI Trinity Large
openrouter_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

# Configuration
MAX_FILE_SIZE = 15 * 1024 * 1024
ALLOWED_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/bmp'}
MIN_PRICE = 1
MAX_PRICE = 10000
MIN_NAME_LEN = 2
MAX_NAME_LEN = 100

# ═══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def suppress_warnings():
    """Suppress PyTorch warnings"""
    import logging
    logging.getLogger('torch').setLevel(logging.CRITICAL)
    logging.getLogger('scipy').setLevel(logging.CRITICAL)

def get_ocr_reader():
    """Get or initialize OCR reader"""
    global ocr_reader
    if ocr_reader is None:
        suppress_warnings()
        print("📊 Initializing OCR reader...")
        try:
            ocr_reader = easyocr.Reader(['en', 'ar'], gpu=False, verbose=False, quantize=True)
            print("✅ OCR ready!")
        except Exception as e:
            print(f"Error: {e}")
            raise
    return ocr_reader

def test_openrouter_connection():
    """Test OpenRouter API connection"""
    try:
        print("🤖 Initializing Arcee AI (OpenRouter)...")
        response = openrouter_client.chat.completions.create(
            model=OPENROUTER_MODEL,
            messages=[{"role": "user", "content": "test"}],
            max_tokens=10
        )
        print(f"✅ Arcee AI ready! ({OPENROUTER_MODEL})")
        return True
    except Exception as e:
        print(f"⚠️  Connection error: {e}")
        return False

def filter_non_food_products(products: List[Dict]) -> List[Dict]:
    """Filter out non-food items like menu sections and categories"""
    # Words that indicate sections, categories, or non-food items
    non_food_keywords = {
        'الأخلات', 'الأكلات', 'أكلات', 'أطباق', 'أصناف', 'أنواع',
        'شوربات', 'فواكه', 'خضار', 'جبن', 'ألبان', 'مشروبات',
        'تصنيفات', 'فئات', 'قائمة', 'قسم', 'مجموعة',
        'خاص', 'عروض', 'جديد', 'مقترح', 'اليوم',
        'المصرية', 'الشامية', 'الساخنة', 'الباردة',
        'تحتوي', 'يحتوي', 'وصفة', 'وصف', 'ملاحظة',
        'إجمالي', 'سعر', 'تكلفة', 'كمية', 'عدد'
    }
    
    filtered = []
    for product in products:
        name = product.get('name', '').strip()
        name_lower = name.lower()
        
        # Skip if any non-food keyword is found
        if any(keyword in name_lower for keyword in non_food_keywords):
            print(f"🚫 Filtered out: {name}")
            continue
        
        # Skip if name is too generic or looks like a section
        if len(name.split()) > 4 and any(word in name_lower for word in ['قائمة', 'أقسام', 'والمرتبات']):
            print(f"🚫 Filtered out (generic): {name}")
            continue
        
        filtered.append(product)
    
    return filtered

def analyze_products_with_arcee(raw_text: str) -> List[Dict]:
    """Use Arcee AI (OpenRouter) to analyze and format products from raw text"""
    try:
        prompt = f"""أنت متخصص في استخراج المنتجات الغذائية والمشروبات من قوائم الطعام العربية.

النص المستخرج من الصورة:
{raw_text}

المهمة: استخرج فقط الأطعمة والمشروبات الحقيقية (ليس تصنيفات أو عناوين) وأرجع JSON:
[
  {{"name": "اسم الطعام/المشروب", "price": رقم_السعر}},
  {{"name": "آخر", "price": رقم_السعر}}
]

القواعد الصارمة:
1. استخراج فقط الأطعمة والمشروبات الفعلية (كشري، كفتة، عصير، إلخ)
2. تجاهل العناوين والتصنيفات والفئات (مثل "الأكلات المصرية" أو "المشوربات")
3. تجاهل الجمل الوصفية والتعليقات
4. استخراج الأسعار كأرقام فقط
5. حذف التكرارات
6. العملة المتوقعة: EGP

أمثلة صحيحة: كشري، فتة، طاجن، محشي، بسبوسة، عصير برتقال
أمثلة خاطئة: الأخلات المصرية، الشوربات، الحلويات، القائمة

أرجع JSON فقط."""
        
        response = openrouter_client.chat.completions.create(
            model=OPENROUTER_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,  # Low temperature for strict extraction
            max_tokens=1000
        )
        
        response_text = response.choices[0].message.content.strip()
        
        # Try to extract JSON from response
        try:
            # Remove markdown code blocks if present
            if response_text.startswith('```'):
                response_text = response_text.split('```')[1]
                if response_text.startswith('json'):
                    response_text = response_text[4:]
            
            products = json.loads(response_text)
            
            # Validate and clean products
            cleaned_products = []
            for product in products:
                if isinstance(product, dict) and 'name' in product:
                    name = str(product.get('name', '')).strip()
                    price = float(product.get('price', 0)) if product.get('price') else 0
                    
                    if MIN_NAME_LEN <= len(name) <= MAX_NAME_LEN:
                        if price == 0 or (MIN_PRICE <= price <= MAX_PRICE):
                            cleaned_products.append({
                                "name": name,
                                "price": price,
                                "currency": "EGP"
                            })
            
            # Filter out non-food items and categories
            print("🔍 Filtering non-food items...")
            filtered_products = filter_non_food_products(cleaned_products)
            
            if filtered_products:
                print(f"🤖 Arcee AI found {len(filtered_products)} food products")
                return filtered_products
            elif cleaned_products:
                print(f"⚠️  All products filtered out, keeping original {len(cleaned_products)}")
                return cleaned_products
            else:
                print(f"⚠️  Arcee AI: No valid products extracted")
                return []
        
        except (json.JSONDecodeError, ValueError) as e:
            print(f"⚠️  Arcee AI JSON parse error: {e}")
            return []
        
    except Exception as e:
        print(f"⚠️  Arcee AI analysis failed: {e}")
        return []

def optimize_image_for_ocr(image_bytes: bytes) -> Tuple[np.ndarray, str]:
    """Optimize image for OCR"""
    try:
        image = Image.open(BytesIO(image_bytes))
        
        # Convert to RGB
        if image.mode in ('RGBA', 'LA', 'P'):
            bg = Image.new('RGB', image.size, (255, 255, 255))
            bg.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
            image = bg
        elif image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Resize if too large
        max_dim = 2560
        if image.width > max_dim or image.height > max_dim:
            ratio = max_dim / max(image.width, image.height)
            new_size = (int(image.width * ratio), int(image.height * ratio))
            image = image.resize(new_size, Image.Resampling.LANCZOS)
        
        # Enhance contrast
        from PIL import ImageEnhance
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.2)
        
        # Save to temp file
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
            temp_path = tmp.name
            image.save(temp_path, 'PNG', quality=95)
        
        image_array = np.array(image)
        return image_array, temp_path
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Image error: {str(e)}")

def extract_text_from_image(image_bytes: bytes) -> str:
    """Extract text using OCR"""
    temp_path = None
    try:
        _, temp_path = optimize_image_for_ocr(image_bytes)
        
        reader = get_ocr_reader()
        results = reader.readtext(temp_path, batch_size=32)
        
        # Extract all text with lower confidence threshold
        extracted_text = "\n".join([
            text.strip() for (_, text, conf) in results 
            if conf > 0.15 and text.strip()
        ])
        
        if not extracted_text.strip():
            raise HTTPException(status_code=400, detail="No text detected in image")
        
        return extracted_text
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OCR failed: {str(e)}")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except:
                pass

def parse_products(text: str) -> List[Dict]:
    """Parse products from text - Arcee AI first, then fallback strategies"""
    products = []
    seen_names = set()
    
    # Strategy 0: Try Arcee AI first (most powerful)
    print("🤖 Trying Arcee AI analysis...")
    arcee_products = analyze_products_with_arcee(text)
    if arcee_products:
        return arcee_products
    
    print("⚠️  Arcee fallback, trying traditional parsing...")
    
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    # Strategy 1: Lines with price separated by common delimiters
    for line in lines:
        patterns = [
            # Format: "Product - 120" or "Product: 120" or "Product 120 EGP"
            r'([a-zA-Z\u0600-\u06FF\s\-\.\'()]+?)\s*[-–—:/]\s*(\d+(?:\.\d{1,2})?)\s*(?:EGP|ج\.م|جنيه|ل\.ع)?',
            # Format: "Product 120" (price at end)
            r'^([a-zA-Z\u0600-\u06FF\s\-\.\'()]+?)\s+(\d+(?:\.\d{1,2})?)(?:\s*(?:EGP|ج\.م|جنيه|ل\.ع))?$',
            # Format: "120 Product" (price at start)
            r'^(\d+(?:\.\d{1,2})?)\s+([a-zA-Z\u0600-\u06FF\s\-\.\'()]+?)(?:\s*(?:EGP|ج\.م|جنيه|ل\.ع))?$',
            # Format: "Product | 120"
            r'([a-zA-Z\u0600-\u06FF\s\-\.\'()]+?)\s*[\|]\s*(\d+(?:\.\d{1,2})?)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, line)
            if match:
                # Determine which groups are name and price
                if pattern.startswith('^(\\d+'):  # Price at start
                    price_str = match.group(1)
                    name = match.group(2)
                else:
                    name = match.group(1)
                    price_str = match.group(2)
                
                name = name.strip()
                
                # Validate name
                if (MIN_NAME_LEN <= len(name) <= MAX_NAME_LEN
                    and name.lower() not in seen_names
                    and not re.match(r'^\d+$', name)):
                    
                    try:
                        price = float(price_str)
                        if MIN_PRICE <= price <= MAX_PRICE:
                            products.append({"name": name, "price": price, "currency": "EGP"})
                            seen_names.add(name.lower())
                            break
                    except ValueError:
                        continue
    
    # Strategy 2: Aggressive price extraction from mixed tokens
    if not products:
        print("⚠️  Strategy 1 failed, trying token-based parsing...")
        tokens = re.split(r'[-–—:/|,\n]', text)
        
        for i in range(len(tokens) - 1):
            token = tokens[i].strip()
            next_token = tokens[i + 1].strip()
            
            if (MIN_NAME_LEN <= len(token) <= MAX_NAME_LEN
                and re.match(r'^[a-zA-Z\u0600-\u06FF\s\-\.\'()]+$', token)):
                
                # Try to find price in next token
                price_match = re.search(r'(\d+(?:\.\d{1,2})?)', next_token)
                if price_match:
                    try:
                        price = float(price_match.group(1))
                        if MIN_PRICE <= price <= MAX_PRICE:
                            if token.lower() not in seen_names:
                                products.append({"name": token, "price": price, "currency": "EGP"})
                                seen_names.add(token.lower())
                    except ValueError:
                        pass
    
    # Strategy 3: Extract product names only (without prices) - FALLBACK
    if not products:
        print("⚠️  Strategy 2 failed, extracting product names only...")
        # Each line is a potential product name
        for line in lines:
            # Check if line looks like a product name (Arabic or English, no price)
            if (MIN_NAME_LEN <= len(line) <= MAX_NAME_LEN
                and re.match(r'^[a-zA-Z\u0600-\u06FF\s\-\.\'()]+$', line)
                and not re.match(r'^\d+', line)
                and line.lower() not in seen_names):
                
                # Add with default price of 0 (meaning price not specified)
                products.append({"name": line, "price": 0, "currency": "EGP"})
                seen_names.add(line.lower())
    
    # Remove duplicates while preserving order
    unique_products = []
    seen = set()
    for product in products:
        key = product['name'].lower()
        if key not in seen:
            unique_products.append(product)
            seen.add(key)
    
    # Filter non-food items at the end
    if unique_products:
        filtered_final = filter_non_food_products(unique_products)
        if filtered_final:
            return filtered_final
    
    return unique_products

# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/analyze-menu")
async def analyze_menu(file: UploadFile = File(...)):
    """Main endpoint"""
    
    try:
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(status_code=400, detail="Invalid image type")
        
        contents = await file.read()
        if len(contents) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="File too large")
        
        print(f"\n📸 Processing: {file.filename}")
        print("🔍 Extracting text...")
        extracted_text = extract_text_from_image(contents)
        print(f"✅ Extracted {len(extracted_text)} chars")
        
        print("📊 Parsing products...")
        print(f"Text preview: {extracted_text[:200]}")
        products = parse_products(extracted_text)
        
        if not products:
            return JSONResponse({
                "success": False,
                "error": "Could not extract any product information from the menu.",
                "extracted_text": extracted_text,
                "suggestions": "• Check if the image is clear and readable\n• Ensure the menu has product names\n• Try a different angle or lighting"
            }, status_code=400)
        
        print(f"✅ Found {len(products)} products")
        
        # Check if any product has a price
        products_with_prices = [p for p in products if p.get('price', 0) > 0]
        
        if products_with_prices:
            total = sum(p['price'] for p in products)
            avg = total / len(products)
            min_price = min(p['price'] for p in products if p['price'] > 0)
            max_price = max(p['price'] for p in products if p['price'] > 0)
        else:
            print("⚠️  No prices found - showing product names only")
            total = 0
            avg = 0
            min_price = 0
            max_price = 0
        
        print(f"✅ Complete! {len(products)} products\n")
        
        return JSONResponse({
            "success": True,
            "products": products,
            "count": len(products),
            "extracted_at": datetime.now().isoformat(),
            "stats": {
                "total_price": total,
                "avg_price": avg,
                "min_price": min_price,
                "max_price": max_price,
                "has_prices": len(products_with_prices) > 0
            }
        })
        
    except HTTPException as e:
        raise e
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@app.post("/login")
async def login(credentials: dict):
    """Verify login credentials"""
    username = credentials.get("username", "").strip()
    password = credentials.get("password", "").strip()
    
    if username == "park123" and password == "123456":
        return JSONResponse({
            "success": True,
            "token": "authenticated"
        })
    else:
        return JSONResponse({
            "success": False,
            "error": "Invalid credentials"
        }, status_code=401)

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    """Serve frontend"""
    return LOGIN_TEMPLATE

@app.get("/app", response_class=HTMLResponse)
async def serve_app():
    """Serve main application"""
    return HTML_TEMPLATE

@app.get("/health")
async def health_check():
    """Health check"""
    return {"status": "healthy", "version": "2.1.0"}

@app.post("/chat")
async def chat_with_arcee(message: dict):
    """Chat endpoint with Arcee AI"""
    try:
        user_message = message.get("message", "").strip()
        if not user_message:
            return JSONResponse({"error": "Empty message"}, status_code=400)
        
        # Send to Arcee AI
        response = openrouter_client.chat.completions.create(
            model=OPENROUTER_MODEL,
            messages=[{"role": "user", "content": user_message}],
            temperature=0.7,
            max_tokens=500
        )
        
        ai_response = response.choices[0].message.content.strip()
        return JSONResponse({
            "success": True,
            "response": ai_response,
            "model": OPENROUTER_MODEL
        })
    
    except Exception as e:
        print(f"❌ Chat error: {e}")
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

# ═══════════════════════════════════════════════════════════════════════════════
# FRONTEND
# ═══════════════════════════════════════════════════════════════════════════════

LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Park - Login</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Poppins', sans-serif;
            background:linear-gradient(135deg, #000000 0%, #5f9cd1 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
        }

        body::before {
            content: '';
            position: fixed;
            top: -50%;
            right: -50%;
            width: 200%;
            height: 200%;
            background: radial-gradient(circle, rgba(255, 255, 255, 0.1) 1px, transparent 1px);
            background-size: 50px 50px;
            animation: moveGrid 20s linear infinite;
            pointer-events: none;
        }

        @keyframes moveGrid {
            0% {
                transform: translate(0, 0);
            }
            100% {
                transform: translate(50px, 50px);
            }
        }

        .login-container {
            position: relative;
            z-index: 10;
            width: 100%;
            max-width: 450px;
            padding: 0 20px;
        }

        .login-card {
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            padding: 50px 40px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
            animation: cardSlide 0.8s ease-out;
        }

        @keyframes cardSlide {
            from {
                opacity: 0;
                transform: translateY(30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .login-header {
            text-align: center;
            margin-bottom: 40px;
        }

        .login-logo {
            font-size: 3.5rem;
            margin-bottom: 15px;
            animation: logoFloat 3s ease-in-out infinite;
        }

        @keyframes logoFloat {
            0%, 100% {
                transform: translateY(0px);
            }
            50% {
                transform: translateY(-10px);
            }
        }

        .login-title {
            font-size: 2rem;
            font-weight: 800;
            background: linear-gradient(135deg, #000000 0%, #5aa6e7 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin-bottom: 10px;
        }

        .login-subtitle {
            color: #666;
            font-size: 0.95rem;
            font-weight: 500;
        }

        .form-group {
            margin-bottom: 25px;
            animation: formSlide 0.8s ease-out;
            animation-fill-mode: both;
        }

        .form-group:nth-child(1) {
            animation-delay: 0.1s;
        }

        .form-group:nth-child(2) {
            animation-delay: 0.2s;
        }

        @keyframes formSlide {
            from {
                opacity: 0;
                transform: translateX(-20px);
            }
            to {
                opacity: 1;
                transform: translateX(0);
            }
        }

        .form-label {
            display: block;
            margin-bottom: 10px;
            font-size: 0.95rem;
            font-weight: 600;
            color: #333;
        }

        .form-input {
            width: 100%;
            padding: 14px 18px;
            border: 2px solid #e0e0e0;
            border-radius: 12px;
            font-family: 'Poppins', sans-serif;
            font-size: 1rem;
            transition: all 0.3s ease;
            background: rgba(255, 255, 255, 0.8);
        }

        .form-input:focus {
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 4px rgba(102, 126, 234, 0.1);
            background: white;
        }

        .form-input::placeholder {
            color: #999;
        }

        .login-btn {
            width: 100%;
            padding: 14px;
            background: linear-gradient(135deg, #00c9ff 0%, #000000 100%);
            color: white;
            border: none;
            border-radius: 12px;
            font-size: 1.05rem;
            font-weight: 700;
            font-family: 'Poppins', sans-serif;
            cursor: pointer;
            transition: all 0.4s ease;
            box-shadow: 0 10px 30px rgba(102, 126, 234, 0.3);
            position: relative;
            overflow: hidden;
            margin-bottom: 20px;
            animation: btnAppear 0.8s ease-out 0.3s both;
        }

        .login-btn::before {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: rgba(255, 255, 255, 0.2);
            transition: left 0.5s ease;
        }

        .login-btn:hover:not(:disabled) {
            transform: translateY(-3px);
            box-shadow: 0 15px 40px rgba(102, 126, 234, 0.4);
        }

        .login-btn:hover:not(:disabled)::before {
            left: 100%;
        }

        .login-btn:disabled {
            opacity: 0.7;
            cursor: not-allowed;
        }

        .error-message {
            display: none;
            padding: 12px 16px;
            background: rgba(231, 76, 60, 0.1);
            border: 1px solid #e74c3c;
            border-radius: 10px;
            color: #c0392b;
            font-size: 0.9rem;
            font-weight: 600;
            margin-bottom: 20px;
            animation: shake 0.3s ease;
        }

        .error-message.show {
            display: block;
        }

        @keyframes shake {
            0%, 100% {
                transform: translateX(0);
            }
            25% {
                transform: translateX(-5px);
            }
            75% {
                transform: translateX(5px);
            }
        }

        .login-footer {
            text-align: center;
            margin-top: 30px;
            padding-top: 25px;
            border-top: 1px solid #e0e0e0;
        }

        .footer-text {
            color: #999;
            font-size: 0.85rem;
            font-weight: 500;
            letter-spacing: 0.5px;
        }

        .designer-name {
            color: #000000;
            font-weight: 700;
        }

        @media (max-width: 480px) {
            .login-card {
                padding: 40px 25px;
            }

            .login-title {
                font-size: 1.5rem;
            }

            .form-input {
                padding: 12px 14px;
                font-size: 16px;
            }

            .login-btn {
                padding: 12px;
                font-size: 1rem;
            }
        }
    </style>
</head>
<body>
    <div class="login-container">
        <div class="login-card">
            <div class="login-header">
                <div class="login-logo" style="font-size: x-large;>welcome to park</div> 
                <div class="login-title">Park</div>
                <div class="login-subtitle">Menu Extractor & Visualizer</div>
            </div>

            <div class="error-message" id="errorMessage"></div>

            <form id="loginForm">
                <div class="form-group">
                    <label class="form-label">Username</label>
                    <input 
                        type="text" 
                        id="username" 
                        class="form-input"
                        placeholder="Enter username"
                        required
                        autocomplete="off"
                    >
                </div>

                <div class="form-group">
                    <label class="form-label">Password</label>
                    <input 
                        type="password" 
                        id="password" 
                        class="form-input"
                        placeholder="Enter password"
                        required
                        autocomplete="off"
                    >
                </div>

                <button type="submit" class="login-btn" id="loginBtn">Login to Park</button>
            </form>

            <div class="login-footer">
                <div class="footer-text">Designed by <span class="designer-name">youssefposaty</span></div>
            </div>
        </div>
    </div>

    <script>
        const loginForm = document.getElementById('loginForm');
        const usernameInput = document.getElementById('username');
        const passwordInput = document.getElementById('password');
        const loginBtn = document.getElementById('loginBtn');
        const errorMessage = document.getElementById('errorMessage');

        // Check if already logged in
        window.addEventListener('load', () => {
            if (sessionStorage.getItem('park_authenticated')) {
                window.location.href = '/app';
            }
        });

        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            
            loginBtn.disabled = true;
            errorMessage.classList.remove('show');

            try {
                const response = await fetch('/login', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        username: usernameInput.value,
                        password: passwordInput.value
                    })
                });

                const data = await response.json();

                if (data.success) {
                    sessionStorage.setItem('park_authenticated', 'true');
                    window.location.href = '/app';
                } else {
                    showError('Invalid username or password');
                    passwordInput.value = '';
                    passwordInput.focus();
                }
            } catch (error) {
                showError('Connection error. Please try again.');
                console.error('Login error:', error);
            } finally {
                loginBtn.disabled = false;
            }
        });

        function showError(message) {
            errorMessage.textContent = message;
            errorMessage.classList.add('show');
        }

        // Allow enter key to submit
        usernameInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') passwordInput.focus();
        });

        passwordInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') loginForm.submit();
        });

        // Auto-focus username on load
        window.addEventListener('load', () => {
            usernameInput.focus();
        });
    </script>
</body>
</html>
"""

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>بارك - استخراج قوائم الطعام</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&display=swap" rel="stylesheet">
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        :root {
            --primary-blue: #0066cc;
            --light-blue: #e6f2ff;
            --dark-blue: #004399;
            --accent-blue: #3399ff;
            --white: #ffffff;
            --light-gray: #f5f7fa;
            --gray: #e0e3e8;
            --dark-gray: #333333;
            --text: #1a1a1a;
            --success: #10b981;
        }

        html {
            scroll-behavior: smooth;
        }

        body {
            font-family: 'Tajawal', sans-serif;
            background: linear-gradient(135deg, #e6f2ff 0%, #ffffff 50%, #f0f8ff 100%);
            color: var(--text);
            min-height: 100vh;
            position: relative;
            overflow-x: hidden;
        }

        body::before {
            content: '';
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: radial-gradient(circle at 20% 80%, rgba(0, 102, 204, 0.05) 0%, transparent 50%),
                        radial-gradient(circle at 80% 20%, rgba(51, 153, 255, 0.05) 0%, transparent 50%);
            pointer-events: none;
            z-index: 0;
        }

        /* Header */
        header {
            background: rgba(0, 102, 204, 0.8);
            backdrop-filter: blur(20px) saturate(180%);
            -webkit-backdrop-filter: blur(20px) saturate(180%);
            padding: 1.2rem 2rem;
            box-shadow: 0 8px 32px rgba(0, 102, 204, 0.15);
            border-bottom: 1px solid rgba(255, 255, 255, 0.2);
            position: sticky;
            top: 0;
            z-index: 1001;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .logout-btn {
            background: rgba(255, 255, 255, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.3);
            color: var(--white);
            padding: 0.6rem 1rem;
            border-radius: 8px;
            font-size: 1.1rem;
            cursor: pointer;
            transition: all 0.3s ease;
            font-weight: 600;
        }

        .logout-btn:hover {
            background: rgba(255, 255, 255, 0.3);
            border-color: rgba(255, 255, 255, 0.5);
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0, 0, 0, 0.2);
        }

        .logout-btn:active {
            transform: translateY(0);
        }

        .logo {
            font-size: 2rem;
            font-weight: 800;
            color: var(--white);
            display: flex;
            align-items: center;
            gap: 0.75rem;
            letter-spacing: 1px;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
            animation: logoGlow 3s ease-in-out infinite;
        }

        @keyframes logoGlow {
            0%, 100% {
                text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
            }
            50% {
                text-shadow: 0 0 20px rgba(255, 255, 255, 0.3), 0 2px 8px rgba(0, 0, 0, 0.3);
            }
        }

        /* Container */
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 2rem;
            animation: fadeIn 0.8s ease-out 0.2s both;
        }

        /* Upload Section */
        .upload-section {
            background: rgba(255, 255, 255, 0.95);
            border: 3px dashed var(--primary-blue);
            border-radius: 24px;
            padding: 4rem 3rem;
            text-align: center;
            margin: 2rem auto;
            max-width: 600px;
            cursor: pointer;
            transition: all 0.5s cubic-bezier(0.4, 0, 0.2, 1);
            box-shadow: 0 10px 40px rgba(0, 102, 204, 0.15);
            backdrop-filter: blur(5px);
            position: relative;
            overflow: hidden;
            animation: sectionAppear 0.8s ease-out 0.3s both;
        }

        @keyframes sectionAppear {
            from {
                opacity: 0;
                transform: translateY(30px) scale(0.95);
            }
            to {
                opacity: 1;
                transform: translateY(0) scale(1);
            }
        }

        .upload-section:hover {
            border-color: var(--accent-blue);
            background: rgba(230, 242, 255, 0.98);
            transform: translateY(-8px);
            box-shadow: 0 20px 60px rgba(0, 102, 204, 0.25);
            border-width: 4px;
        }

        .upload-section.dragover {
            border-color: var(--accent-blue);
            background: linear-gradient(135deg, rgba(230, 242, 255, 0.99), rgba(51, 153, 255, 0.08));
            transform: scale(1.03);
            box-shadow: 0 25px 70px rgba(0, 102, 204, 0.35);
            border-width: 4px;
        }

        .upload-icon {
            font-size: 5rem;
            margin-bottom: 2rem;
            animation: floatGlow 4s cubic-bezier(0.4, 0, 0.6, 1) infinite;
            display: inline-block;
            filter: drop-shadow(0 0 15px rgba(0, 102, 204, 0.3));
        }

        @keyframes floatGlow {
            0%, 100% { 
                transform: translateY(0px) scale(1);
                filter: drop-shadow(0 0 15px rgba(0, 102, 204, 0.3));
            }
            50% { 
                transform: translateY(-20px) scale(1.05);
                filter: drop-shadow(0 0 30px rgba(0, 102, 204, 0.6));
            }
        }

        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.7; }
        }

        @keyframes bounce {
            0%, 100% { transform: translateY(0); }
            50% { transform: translateY(-8px); }
        }

        @keyframes glow {
            0%, 100% { box-shadow: 0 0 5px rgba(0, 102, 204, 0.3); }
            50% { box-shadow: 0 0 25px rgba(0, 102, 204, 0.6); }
        }

        .upload-text {
            font-size: 1.8rem;
            font-weight: 800;
            margin-bottom: 1rem;
            color: var(--text);
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            letter-spacing: 0.5px;
        }

        .upload-subtext {
            color: #666;
            margin-bottom: 2.5rem;
            font-size: 1rem;
            font-weight: 500;
            line-height: 1.6;
        }

        #fileInput { display: none; }

        .upload-btn {
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            color: var(--white);
            border: none;
            padding: 1.3rem 3rem;
            border-radius: 16px;
            font-size: 1.2rem;
            font-weight: 800;
            cursor: pointer;
            box-shadow: 0 10px 30px rgba(0, 102, 204, 0.4);
            transition: all 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
            font-family: 'Tajawal', sans-serif;
            position: relative;
            overflow: hidden;
            letter-spacing: 0.5px;
            animation: btnGrowth 0.8s ease-out 0.5s both;
        }

        @keyframes btnGrowth {
            from {
                opacity: 0;
                transform: scale(0.8);
            }
            to {
                opacity: 1;
                transform: scale(1);
            }
        }

        .upload-btn::before {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: rgba(255, 255, 255, 0.2);
            transition: left 0.6s ease;
            z-index: 1;
        }

        .upload-btn:hover:not(:disabled) {
            transform: translateY(-6px) scale(1.08);
            box-shadow: 0 18px 50px rgba(0, 102, 204, 0.5);
        }

        .upload-btn:hover:not(:disabled)::before {
            left: 100%;
        }

        .upload-btn:active:not(:disabled) {
            transform: translateY(-2px) scale(1.05);
        }

        .upload-btn:disabled {
            opacity: 0.6;
            cursor: not-allowed;
        }

        /* Loading */
        .loading {
            display: none;
            text-align: center;
            padding: 3rem;
            animation: fadeIn 0.5s ease;
        }

        .loading.active { 
            display: block;
            animation: fadeIn 0.5s ease;
        }

        .spinner {
            width: 60px;
            height: 60px;
            border: 4px solid var(--light-blue);
            border-top-color: var(--primary-blue);
            border-radius: 50%;
            animation: spin 1.2s linear infinite;
            margin: 0 auto 1.5rem;
            box-shadow: 0 0 20px rgba(0, 102, 204, 0.3);
        }

        @keyframes spin { 
            to { transform: rotate(360deg); } 
        }

        .loading-text {
            color: var(--primary-blue);
            font-size: 1.1rem;
            font-weight: 600;
            animation: pulse 1.5s ease-in-out infinite;
        }

        /* Error Box */
        .error-box {
            background: rgba(239, 68, 68, 0.1);
            border: 2px solid #ef4444;
            border-radius: 12px;
            padding: 1.25rem;
            margin: 1.5rem 0;
            color: #dc2626;
            display: none;
            animation: slideDown 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
        }

        .error-box.active { 
            display: block;
            animation: slideDown 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
        }

        @keyframes slideDown {
            from { 
                opacity: 0; 
                transform: translateY(-30px) rotateX(10deg);
            }
            to { 
                opacity: 1; 
                transform: translateY(0) rotateX(0);
            }
        }

        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }

        /* Stats */
        .stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }

        .stat-card {
            background: var(--white);
            border-radius: 16px;
            padding: 2rem;
            text-align: center;
            border: 1px solid var(--gray);
            box-shadow: 0 4px 15px rgba(0, 102, 204, 0.08);
            transition: all 0.4s ease;
            animation: statsSlideIn 0.6s ease-out;
        }

        @keyframes statsSlideIn {
            from {
                opacity: 0;
                transform: translateY(20px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .stat-card:hover {
            transform: translateY(-8px) scale(1.02);
            box-shadow: 0 12px 30px rgba(0, 102, 204, 0.15);
            border-color: var(--accent-blue);
            background: linear-gradient(135deg, var(--white), var(--light-blue));
        }

        .stat-value {
            font-size: 2.5rem;
            font-weight: 800;
            color: var(--primary-blue);
            margin-bottom: 0.75rem;
            animation: countUp 0.8s ease-out;
        }

        @keyframes countUp {
            from {
                opacity: 0;
                transform: scale(0.5);
            }
            to {
                opacity: 1;
                transform: scale(1);
            }
        }

        .stat-label {
            color: #666;
            font-size: 0.95rem;
            font-weight: 600;
            text-transform: capitalize;
        }

        /* Products Section */
        .products-section {
            display: none;
        }

        .products-section.active {
            display: block;
            animation: fadeIn 0.6s ease;
        }

        .products-title {
            font-size: 2rem;
            font-weight: 800;
            margin-bottom: 2rem;
            color: var(--text);
            text-align: center;
        }

        /* Products Grid */
        .products-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 2.5rem;
            margin: 3rem 0;
        }

        /* Product Card */
        .product-card {
            background: linear-gradient(135deg, var(--white) 0%, #f8fbff 100%);
            border-radius: 24px;
            padding: 0;
            box-shadow: 0 8px 24px rgba(0, 102, 204, 0.12);
            transition: all 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
            border: 2px solid rgba(0, 102, 204, 0.3);
            animation: cardSlideIn 0.7s ease-out;
            position: relative;
            overflow: hidden;
        }

        .product-card::before {
            content: '';
            position: absolute;
            top: 0;
            right: 0;
            width: 100%;
            height: 100%;
            background: linear-gradient(135deg, rgba(51, 153, 255, 0.1), transparent);
            transition: all 0.6s ease;
        }

        @keyframes cardSlideIn {
            from { 
                opacity: 0; 
                transform: translateY(40px) rotateX(15deg) scale(0.95);
            }
            to { 
                opacity: 1; 
                transform: translateY(0) rotateX(0) scale(1);
            }
        }

        .product-card:hover {
            transform: translateY(-16px) scale(1.02);
            box-shadow: 0 28px 60px rgba(0, 102, 204, 0.25);
            border-color: var(--accent-blue);
        }

        .product-card:hover::before {
            background: linear-gradient(135deg, rgba(51, 153, 255, 0.2), rgba(0, 102, 204, 0.1));
        }

        .product-body {
            padding: 2.5rem 2rem;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            min-height: 280px;
            text-align: center;
            position: relative;
            z-index: 1;
        }

        .product-name {
            font-weight: 800;
            font-size: 1.4rem;
            margin-bottom: 2rem;
            line-height: 1.7;
            color: var(--text);
            word-wrap: break-word;
            animation: nameSlideIn 0.7s ease-out 0.1s both;
        }

        @keyframes nameSlideIn {
            from {
                opacity: 0;
                transform: translateY(20px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .product-actions {
            display: flex;
            gap: 0.75rem;
            width: 100%;
        }

        .pinterest-btn {
            flex: 1;
            background: linear-gradient(135deg, #e60023, #d50d2e);
            color: var(--white);
            border: none;
            padding: 0.9rem 1.2rem;
            border-radius: 12px;
            font-size: 0.95rem;
            font-weight: 700;
            cursor: pointer;
            transition: all 0.4s cubic-bezier(0.34, 1.56, 0.64, 1);
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 0.5rem;
            font-family: 'Tajawal', sans-serif;
            box-shadow: 0 6px 20px rgba(230, 0, 35, 0.2);
            position: relative;
            overflow: hidden;
            animation: btnSlideIn 0.7s ease-out 0.3s both;
        }

        @keyframes btnSlideIn {
            from {
                opacity: 0;
                transform: translateY(30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .pinterest-btn::before {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: rgba(255, 255, 255, 0.2);
            transition: left 0.5s ease;
        }

        .pinterest-btn:hover {
            transform: translateY(-4px) scale(1.05);
            box-shadow: 0 12px 35px rgba(230, 0, 35, 0.35);
        }

        .pinterest-btn:hover::before {
            left: 100%;
        }

        .pinterest-btn:active {
            transform: translateY(-1px);
        }

        /* Action Buttons */
        .action-buttons {
            display: flex;
            gap: 1rem;
            margin-top: 2.5rem;
            justify-content: center;
            flex-wrap: wrap;
        }

        .btn {
            padding: 0.9rem 2rem;
            border: none;
            border-radius: 12px;
            font-weight: 700;
            font-size: 1rem;
            cursor: pointer;
            transition: all 0.4s cubic-bezier(0.34, 1.56, 0.64, 1);
            font-family: 'Tajawal', sans-serif;
            position: relative;
            overflow: hidden;
            animation: btnAppear 0.6s ease-out;
        }

        @keyframes btnAppear {
            from {
                opacity: 0;
                transform: translateY(20px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .btn-primary {
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            color: var(--white);
            box-shadow: 0 6px 20px rgba(0, 102, 204, 0.3);
        }

        .btn-primary::after {
            content: '';
            position: absolute;
            top: 50%;
            left: 50%;
            width: 0;
            height: 0;
            background: rgba(255, 255, 255, 0.3);
            border-radius: 50%;
            transform: translate(-50%, -50%);
            transition: width 0.6s, height 0.6s;
        }

        .btn-primary:hover::after {
            width: 300px;
            height: 300px;
        }

        .btn-primary:hover {
            transform: translateY(-4px) scale(1.05);
            box-shadow: 0 14px 40px rgba(0, 102, 204, 0.5);
        }

        .btn-secondary {
            background: var(--light-blue);
            color: var(--primary-blue);
            border: 2px solid var(--primary-blue);
        }

        .btn-secondary:hover {
            background: var(--primary-blue);
            color: var(--white);
            transform: translateY(-4px) scale(1.05);
            box-shadow: 0 14px 40px rgba(0, 102, 204, 0.5);
        }

        /* Chat Box */
        .chat-box {
            position: fixed;
            bottom: 2rem;
            left: 2rem;
            width: 380px;
            height: 600px;
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0, 102, 204, 0.2);
            border: 1px solid rgba(0, 102, 204, 0.1);
            display: flex;
            flex-direction: column;
            animation: slideUp 0.5s cubic-bezier(0.34, 1.56, 0.64, 1);
            z-index: 1000;
        }

        @keyframes slideUp {
            from {
                opacity: 0;
                transform: translateY(30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .chat-header {
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            color: var(--white);
            padding: 1.5rem;
            border-radius: 20px 20px 0 0;
            font-weight: 700;
            font-size: 1.1rem;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .chat-messages {
            flex: 1;
            overflow-y: auto;
            padding: 1.5rem;
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }

        .message {
            display: flex;
            gap: 0.75rem;
            animation: messageSlide 0.4s ease-out;
        }

        @keyframes messageSlide {
            from {
                opacity: 0;
                transform: translateY(10px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .message.user {
            justify-content: flex-end;
        }

        .message-content {
            max-width: 80%;
            padding: 0.8rem 1.2rem;
            border-radius: 12px;
            word-wrap: break-word;
            line-height: 1.5;
            font-size: 0.95rem;
        }

        .message.bot .message-content {
            background: var(--light-blue);
            color: var(--text);
            border-radius: 12px 12px 12px 0;
        }

        .message.user .message-content {
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            color: var(--white);
            border-radius: 12px 12px 0 12px;
        }

        .chat-input-box {
            padding: 1.2rem;
            border-top: 1px solid var(--gray);
            display: flex;
            gap: 0.75rem;
            background: var(--light-gray);
            border-radius: 0 0 20px 20px;
        }

        .chat-input {
            flex: 1;
            border: 2px solid var(--gray);
            border-radius: 25px;
            padding: 0.75rem 1.2rem;
            font-family: 'Tajawal', sans-serif;
            font-size: 0.95rem;
            transition: all 0.3s ease;
        }

        .chat-input:focus {
            outline: none;
            border-color: var(--primary-blue);
            box-shadow: 0 0 15px rgba(0, 102, 204, 0.2);
        }

        .chat-send-btn {
            background: linear-gradient(135deg, var(--primary-blue), var(--accent-blue));
            color: var(--white);
            border: none;
            border-radius: 50%;
            width: 40px;
            height: 40px;
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            font-size: 1.2rem;
            transition: all 0.3s ease;
        }

        .chat-send-btn:hover {
            transform: scale(1.1);
            box-shadow: 0 5px 20px rgba(0, 102, 204, 0.4);
        }

        .chat-send-btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }

        @media (max-width: 768px) {
            .chat-box {
                width: 90%;
                height: 70vh;
                bottom: 1rem;
                left: 1rem;
                right: 1rem;
            }
        }
    </style>
</head>
<body>
    <header>
        <div class="logo">بارك</div>
        <button class="logout-btn" id="logoutBtn" title="Logout">🚪</button>
    </header>

    <div class="container">
        <div class="upload-section" id="uploadSection">
            <div class="upload-icon">📸</div>
            <div class="upload-text">حمّل صورة القائمة</div>
            <div class="upload-subtext">اسحب الصورة هنا أو اضغط للاختيار</div>
            <input type="file" id="fileInput" accept="image/*">
            <button class="upload-btn" id="uploadBtn">📁 اختر صورة</button>
        </div>

        <div class="loading" id="loading">
            <div class="spinner"></div>
            <div class="loading-text">🔍 جاري تحليل القائمة...</div>
        </div>

        <div class="error-box" id="errorBox">
            <div id="errorMessage"></div>
        </div>

        <div class="products-section" id="productsSection">
            <div class="products-title">🍽️ المنتجات المستخرجة</div>

            <div class="stats">
                <div class="stat-card">
                    <div class="stat-value" id="productCount">0</div>
                    <div class="stat-label">إجمالي المنتجات</div>
                </div>
            </div>

            <div class="products-grid" id="productsGrid"></div>

            <div class="action-buttons">
                <button class="btn btn-primary" id="downloadBtn">⬇️ تحميل JSON</button>
                <button class="btn btn-secondary" id="resetBtn">↻ تحليل آخر</button>
            </div>
        </div>
    </div>

    <!-- Chat Box -->
    <div class="chat-box" id="chatBox">
        <div class="chat-header">مساعد عملاء بارك </div>
        <div class="chat-messages" id="chatMessages"></div>
        <div class="chat-input-box">
            <input type="text" class="chat-input" id="chatInput" placeholder="اكتب سؤالك...">
            <button class="chat-send-btn" id="chatSendBtn">➤</button>
        </div>
    </div>

    <script>
        // Check if user is authenticated
        window.addEventListener('load', () => {
            if (!sessionStorage.getItem('park_authenticated')) {
                window.location.href = '/';
            }
        });

        let currentProducts = [];

        const uploadSection = document.getElementById('uploadSection');
        const fileInput = document.getElementById('fileInput');
        const uploadBtn = document.getElementById('uploadBtn');
        const loading = document.getElementById('loading');
        const errorBox = document.getElementById('errorBox');
        const errorMessage = document.getElementById('errorMessage');
        const productsSection = document.getElementById('productsSection');
        const productsGrid = document.getElementById('productsGrid');
        const downloadBtn = document.getElementById('downloadBtn');
        const resetBtn = document.getElementById('resetBtn');

        uploadBtn.addEventListener('click', () => fileInput.click());

        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length) handleFileUpload(e.target.files[0]);
        });

        uploadSection.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadSection.classList.add('dragover');
        });

        uploadSection.addEventListener('dragleave', () => {
            uploadSection.classList.remove('dragover');
        });

        uploadSection.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadSection.classList.remove('dragover');
            if (e.dataTransfer.files.length) handleFileUpload(e.dataTransfer.files[0]);
        });

        async function handleFileUpload(file) {
            if (!file.type.startsWith('image/')) {
                showError('⚠️ الرجاء تحميل صورة');
                return;
            }

            if (file.size > 15 * 1024 * 1024) {
                showError('⚠️ حجم الملف كبير جداً (أكثر من 15MB)');
                return;
            }

            errorBox.classList.remove('active');
            loading.classList.add('active');
            uploadBtn.disabled = true;

            try {
                const formData = new FormData();
                formData.append('file', file);

                const response = await fetch('/analyze-menu', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();

                if (!response.ok || !data.success) {
                    throw new Error(data.detail || 'فشل التحليل');
                }

                currentProducts = data.products;
                displayProducts(data);

            } catch (error) {
                showError('❌ ' + error.message);
            } finally {
                loading.classList.remove('active');
                uploadBtn.disabled = false;
            }
        }

        function displayProducts(data) {
            productsGrid.innerHTML = '';

            data.products.forEach((product, index) => {
                const card = document.createElement('div');
                card.className = 'product-card';
                card.style.animationDelay = (index * 0.08) + 's';
                
                const pinterestUrl = `https://www.pinterest.com/search/pins/?q=${encodeURIComponent(product.name)}`;
                
                card.innerHTML = `
                    <div class="product-body">
                        <div class="product-name">${product.name}</div>
                        <div class="product-actions">
                            <button class="pinterest-btn" onclick="window.open('${pinterestUrl}', '_blank')">
                                📌 بنترست
                            </button>
                        </div>
                    </div>
                `;
                productsGrid.appendChild(card);
            });

            const hasPrice = data.stats.has_prices;
            document.getElementById('productCount').textContent = data.count;

            productsSection.classList.add('active');
        }

        function showError(message) {
            errorMessage.textContent = message;
            errorBox.classList.add('active');
        }

        downloadBtn.addEventListener('click', () => {
            if (!currentProducts.length) return;

            const data = {
                timestamp: new Date().toISOString(),
                totalProducts: currentProducts.length,
                products: currentProducts
            };

            const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `قائمة_${Date.now()}.json`;
            link.click();
            URL.revokeObjectURL(url);
        });

        resetBtn.addEventListener('click', () => {
            currentProducts = [];
            fileInput.value = '';
            productsSection.classList.remove('active');
            errorBox.classList.remove('active');
        });

        console.log('✅ بارك - جاهز للاستخدام!');

        // Chat Bot Functionality
        const chatBox = document.getElementById('chatBox');
        const chatMessages = document.getElementById('chatMessages');
        const chatInput = document.getElementById('chatInput');
        const chatSendBtn = document.getElementById('chatSendBtn');

        function addMessageToChat(message, isUser) {
            const messageDiv = document.createElement('div');
            messageDiv.className = `message ${isUser ? 'user' : 'bot'}`;
            
            const contentDiv = document.createElement('div');
            contentDiv.className = 'message-content';
            contentDiv.textContent = message;
            
            messageDiv.appendChild(contentDiv);
            chatMessages.appendChild(messageDiv);
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }

        async function sendChatMessage() {
            const message = chatInput.value.trim();
            if (!message) return;

            addMessageToChat(message, true);
            chatInput.value = '';
            chatSendBtn.disabled = true;

            try {
                const response = await fetch('/chat', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ message })
                });

                const data = await response.json();
                if (data.response) {
                    addMessageToChat(data.response, false);
                } else {
                    addMessageToChat('⚠️ حدث خطأ في الاتصال، حاول مجدداً', false);
                }
            } catch (error) {
                addMessageToChat('❌ خطأ في الاتصال بـ Arcee AI', false);
                console.error('Chat error:', error);
            } finally {
                chatSendBtn.disabled = false;
                chatInput.focus();
            }
        }

        chatSendBtn.addEventListener('click', sendChatMessage);
        chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendChatMessage();
        });

        // Add welcome message
        addMessageToChat('ازيك ي هشام لو احتاجت اي حاجه اسألني هجاوب عليك عشان متوهش بس 👋', false);

        // Logout functionality
        const logoutBtn = document.getElementById('logoutBtn');
        logoutBtn.addEventListener('click', () => {
            if (confirm('Are you sure you want to logout?')) {
                sessionStorage.removeItem('park_authenticated');
                window.location.href = '/';
            }
        });
    </script>
</body>
</html>
"""

# ═══════════════════════════════════════════════════════════════════════════════
# START SERVER
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 80)
    print("🍽️  AI Menu Extractor & Visualizer v2.2")
    print("Optimized - Lightweight - Powered by Arcee AI (OpenRouter)")
    print("")
    print("📍 http://localhost:8000")
    print("📊 Docs: http://localhost:8000/docs")
    print("=" * 80)
    
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
