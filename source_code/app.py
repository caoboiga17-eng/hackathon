import streamlit as st
import fitz
import pytesseract
import io
import re
import unicodedata
import pandas as pd
from PIL import Image, ImageOps, ImageFilter



# ==========================================
# 1. CAU HINH
# ==========================================

st.set_page_config(
    page_title="AI CREDIT FILE REVIEWER",
    page_icon="📄",
    layout="wide"
)

import os
import shutil

if os.name == "nt":
    win_tesseract = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(win_tesseract):
        pytesseract.pytesseract.tesseract_cmd = win_tesseract
else:
    linux_tesseract = shutil.which("tesseract") or "/usr/bin/tesseract"
    pytesseract.pytesseract.tesseract_cmd = linux_tesseract

st.title("AI CREDIT FILE REVIEWER")
st.subheader("Trích xuất và kiểm tra chất lượng hồ sơ tín dụng KHCN")

st.info(
    "Phiên bản thử nghiệm: Đọc PDF, nhận diện thông tin "
    "và kiểm tra tính nhất quán dữ liệu cơ bản."
)

# ==========================================
# 2. HAM CHUAN HOA VAN BAN
# ==========================================

def normalize_text(text):

    text = unicodedata.normalize("NFD", text)

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    # Chuyen chu Đ/đ thanh D/d
    text = text.replace("Đ", "D")
    text = text.replace("đ", "d")

    return text.lower().strip()


def clean_ocr_spelling(text):
    if not text:
        return ""

    cleaned = text

    # 1. Sua cac loi chinh ta tieng Viet & thuat ngu ho so thuong gap do OCR
    replacements = [
        (r"\bDat\s+ở\s+tại\s+đô\s+th[il1]\b", "Đất ở tại đô thị"),
        (r"\bDat\s+o\s+tai\s+do\s+th[il1]\b", "Đất ở tại đô thị"),
        (r"\bSử\s+dụng\s+chung\s+của\s+vợ\s+và\s+chồng\b", "Sử dụng chung của vợ và chồng"),
        (r"\bSử\s+dung\s+chung\s+cua\s+vo\s+va\s+chong\b", "Sử dụng chung của vợ và chồng"),
        (r"\bSử\s+dụng\s+chung\s+của\s+vợ\s+chồng\b", "Sử dụng chung của vợ và chồng"),
        (r"\bSử\s+dụng\s+chung\s+của\s+chồng\b", "Sử dụng chung của vợ và chồng"),
        (r"\bThửa\s+dat\s+s[oô]\b", "Thửa đất số"),
        (r"\btờ\s*ban\s*đ[oồ]\s*s[oô]\b", "tờ bản đồ số"),
        (r"\btờ\s*ban\s*do\s*s[oô]\b", "tờ bản đồ số"),
        (r"\bDiện\s*tích\s*:\s*99[.,]7662\b", "Diện tích: 99,7m²"),
        (r"\b99[.,]7m6\b", "99,7m²"),
        (r"\bngười\s+sử\s+dung\s+đất\b", "người sử dụng đất"),
        (r"\btai\s+sản\s+gắn\s+liền\s+với\s+đất\b", "tài sản gắn liền với đất"),
        (r"\bthay\s+đôi\s+sau\s+khi\s+cấp\b", "thay đổi sau khi cấp"),
        (r"\bGiây\s+chứng\s+nhận\b", "Giấy chứng nhận"),
        # 2. Chuan hoa dia danh / tinh thanh pho bien (dac biet khu vuc Phu Yen - Dak Lak - Tuy Hoa)
        (r"\bTỉnh\s+Đắk\s+Lắc\b", "Tỉnh Đắk Lắk"),
        (r"\bĐắk\s+Lắc\b", "Đắk Lắk"),
        (r"\bTinh\s+Dak\s+Lak\b", "Tỉnh Đắk Lắk"),
        (r"\bDak\s+Lak\b", "Đắk Lắk"),
        (r"\bPhường\s+Tuy\s+Hoà\b", "Phường Tuy Hòa"),
        (r"\bTuy\s+Hoà\b", "Tuy Hòa"),
        (r"\bBáo\s+tàng\b", "Bảo tàng"),
        (r"\bBảo\s+tìng\b", "Bảo tàng"),
        (r"\bPhú\s+Yên\b", "Phú Yên"),
        (r"\bĐông\s+Hòa\b", "Đông Hòa"),
        (r"\bHòa\s+Xuân\s+Tây\b", "Hòa Xuân Tây"),
        # Làm sạch nhiễu phổ biến trên CCCD
        (r"\bPSTRAN\s+NGOC\s+S0N\b", "TRAN NGOC SON"),
        (r"\bTR[AÂĂ]N\s+NG[OÔƠ]C\s+S[0O]N\b", "Trần Ngọc Sơn"),
        (r"\bPlace\s+of\s+origin\s*/?\s*Quê\s*quán\s*:?\s*", "Quê quán: "),
        (r"\bPlace\s+of\s+residence\s*/?\s*Nơi\s*thường\s*trú\s*:?\s*", "Nơi thường trú: "),
        (r"\bDate\s+of\s+birth\s*/?\s*Ngày\s*sinh\s*:?\s*", "Ngày sinh: "),
        (r"\bSex\s*/?\s*Giới\s*tính\s*:?\s*", "Giới tính: "),
        (r"\bNationality\s*/?\s*Quốc\s*tịch\s*:?\s*", "Quốc tịch: "),
        (r"\bDate,\s*month,\s*year\s*/?\s*Ngày,\s*tháng,\s*năm\s*:?\s*", "Ngày cấp: "),
    ]

    for pattern, target in replacements:
        cleaned = re.sub(pattern, target, cleaned, flags=re.IGNORECASE)

    # Gom khoang trang thua tren tung dong nhung giu ngat dong
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


CCCD_FIELDS = [
    "Họ và tên",
    "Số CCCD",
    "Ngày sinh",
    "Giới tính",
    "Quốc tịch",
    "Quê quán",
    "Nơi thường trú",
    "Ngày cấp",
    "Cơ quan cấp",
]

LAND_FIELDS = [
    "Người sử dụng đất",
    "Số CCCD của người sử dụng",
    "Số thửa đất",
    "Tờ bản đồ",
    "Diện tích",
    "Loại đất",
    "Thời hạn sử dụng",
    "Hình thức sử dụng",
    "Địa chỉ thửa đất",
    "Số phát hành giấy chứng nhận",
    "Số vào sổ cấp giấy chứng nhận",
]

BUSINESS_FIELDS = [
    "Mã số hộ kinh doanh",
    "Tên hộ kinh doanh",
    "Chủ hộ kinh doanh",
    "Số CCCD chủ hộ",
    "Địa chỉ trụ sở",
    "Ngành nghề kinh doanh",
    "Mã ngành",
    "Vốn kinh doanh",
    "Ngày đăng ký",
]

CREDIT_FIELDS = [
    "Họ tên",
    "CCCD",
    "Ngày cấp",
    "Doanh thu",
    "Chi phí",
    "Trả lãi ngân hàng",
    "Lợi nhuận",
    "Giá trị tài sản",
    "Vốn tự có",
    "Số tiền vay",
    "Phương án vay vốn",
]


def _get_gemini_client():
    try:
        from google import genai as _genai
        from google.genai import types as _types
    except Exception:
        _genai = globals().get("genai")
        _types = globals().get("types")

    if _genai is None:
        return None
    if genai is None:
        return None

    api_key = None
    try:
        if "GEMINI_API_KEY" in st.secrets:
            api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        api_key = None

    if not api_key:
        api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        return None

    try:
        return genai.Client(api_key=str(api_key).strip())
    except Exception:
        return None


def _parse_json_object(raw_text):
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
        return None


def extract_with_gemini_vision(pil_image, doc_type_hint=None, ocr_fallback_text=""):
    """
    Gửi trực tiếp ảnh trang tài liệu (PIL.Image) lên Gemini để nhận diện loại giấy tờ
    và trích xuất dữ liệu có cấu trúc theo từng nhóm hồ sơ.
    """
    client = _get_gemini_client()
    if client is None or pil_image is None:
        return None

    # Thu gọn kích thước vừa đủ đọc rõ chữ mà vẫn gửi nhanh
    img = pil_image.copy()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    w, h = img.size
    max_side = max(w, h)
    if max_side > 1800:
        scale = 1800 / max_side
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    schema_guide = {
        "CCCD": CCCD_FIELDS,
        "Đăng ký kinh doanh": BUSINESS_FIELDS,
        "Tài sản": LAND_FIELDS,
        "Đề nghị vay vốn": CREDIT_FIELDS,
    }

    prompt = (
        "Bạn là chuyên viên thẩm định hồ sơ tín dụng cá nhân (KHCN).\n"
        "Hãy quan sát trực tiếp hình ảnh tài liệu và trả về DUY NHẤT một đối tượng JSON hợp lệ theo cấu trúc sau:\n"
        "{\n"
        '  "doc_category": "CCCD" | "Đăng ký kinh doanh" | "Tài sản" | "Đề nghị vay vốn" | "Khác",\n'
        '  "fields": { ... }\n'
        "}\n\n"
        "Quy tắc bắt buộc:\n"
        "1. Chọn doc_category phù hợp nhất với tài liệu trong ảnh"
        + (f" (gợi ý từ hệ thống: {doc_type_hint}).\n" if doc_type_hint else ".\n")
        + "2. Trong 'fields', chỉ dùng đúng các key thuộc danh sách tương ứng của loại tài liệu đó:\n"
        f"   - CCCD: {json.dumps(CCCD_FIELDS, ensure_ascii=False)}\n"
        f"   - Đăng ký kinh doanh: {json.dumps(BUSINESS_FIELDS, ensure_ascii=False)}\n"
        f"   - Tài sản: {json.dumps(LAND_FIELDS, ensure_ascii=False)}\n"
        f"   - Đề nghị vay vốn: {json.dumps(CREDIT_FIELDS, ensure_ascii=False)}\n"
        "3. Đọc chính xác tiếng Việt có dấu, chữ viết hoa, số CCCD (12 chữ số), ngày tháng, địa chỉ.\n"
        "4. Không lấy tiêu đề biểu mẫu làm Tên hộ kinh doanh; không lấy số CCCD 12 số làm Mã số hộ kinh doanh nếu văn bản có mã số riêng.\n"
        "5. Các trường tiền tệ (Doanh thu, Chi phí, Trả lãi ngân hàng, Lợi nhuận, Giá trị tài sản, Vốn tự có, Số tiền vay, Vốn kinh doanh): "
        "nếu có số rõ ràng thì trả về số nguyên (int) theo VNĐ; nếu không có thì trả về null.\n"
        "6. Trường nào ảnh không có hoặc không đọc được rõ thì để null, tuyệt đối không bịa.\n"
    )

    if ocr_fallback_text and ocr_fallback_text.strip():
        prompt += f"\nVăn bản OCR tham khảo (có thể sai dấu/ký tự, chỉ dùng để đối chiếu):\n{ocr_fallback_text[:2500]}"

    try:
        config = None
        if types is not None:
            config = types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[img, prompt],
            config=config,
        )
        parsed = _parse_json_object(getattr(response, "text", ""))
        if not parsed:
            return None

        category = parsed.get("doc_category") or doc_type_hint or "Khác"
        raw_fields = parsed.get("fields")
        if not isinstance(raw_fields, dict):
            raw_fields = {k: v for k, v in parsed.items() if k != "doc_category"}

        target_keys = schema_guide.get(category)
        if not target_keys:
            return {"doc_category": category, "fields": raw_fields}

        normalized_fields = {}
        for k in target_keys:
            val = raw_fields.get(k)
            if val in ("", "Chưa nhận diện được", "null", "None"):
                val = None
            if isinstance(val, str):
                val = re.sub(r"\s+", " ", val).strip()
                if not val:
                    val = None
            normalized_fields[k] = val

        return {"doc_category": category, "fields": normalized_fields}
    except Exception:
        return None



def refine_extraction_with_gemini(doc_label, raw_ocr_text, current_data, expected_keys):
    client = _get_gemini_client()
    if client is None or not raw_ocr_text or not raw_ocr_text.strip():
        return current_data

    import json

    prompt = (
        "Bạn là chuyên viên thẩm định hồ sơ tín dụng. Hãy đọc văn bản OCR thô (có thể lỗi dấu, lỗi ký tự OCR) "
        f"của tài liệu [{doc_label}] và đối chiếu dữ liệu trích xuất ban đầu để trả về JSON sạch, chuẩn xác nhất.\n"
        "Quy tắc:\n"
        "- Chỉ dùng các key có trong danh sách keys yêu cầu.\n"
        "- Sửa lỗi OCR rõ ràng (ví dụ: S0N -> Sơn, 054091002627 giữ nguyên 12 số, loại bỏ ký tự rác như =, <a WE 2 >, 'Ong ' dư nếu không thuộc tên).\n"
        "- Không nhầm số CCCD (12 số) thành Mã số hộ kinh doanh nếu văn bản có mã số riêng, và không lấy tiêu đề biểu mẫu làm Tên hộ kinh doanh.\n"
        "- Với trường số tiền (Doanh thu, Chi phí, Trả lãi ngân hàng, Lợi nhuận, Giá trị tài sản, Vốn tự có, Số tiền vay): trả về số nguyên (int) tính theo VNĐ nếu rõ ràng, hoặc null nếu không có.\n"
        "- Trường nào không có trong văn bản thì để null, không bịa.\n\n"
        f"Keys yêu cầu: {json.dumps(expected_keys, ensure_ascii=False)}\n"
        f"Dữ liệu ban đầu: {json.dumps(current_data, ensure_ascii=False)}\n"
        f"Văn bản OCR:\n{raw_ocr_text[:6000]}"
    )

    try:
        config = None
        if types is not None:
            config = types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=config,
        )
        raw_json = (resp.text or "").strip()
        if raw_json.startswith("```"):
            raw_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_json, flags=re.IGNORECASE).strip()
        parsed = json.loads(raw_json)
        if not isinstance(parsed, dict):
            return current_data

        merged = dict(current_data)
        for k in expected_keys:
            if k in parsed and parsed[k] not in (None, "", "Chưa nhận diện được"):
                val = parsed[k]
                if isinstance(val, str):
                    val = re.sub(r"\s+", " ", val).strip(" =|<>")
                merged[k] = val if val != "" else merged.get(k)
        return merged
    except Exception:
        return current_data

# ==================================
# NHAN DIEN LOAI TAI LIEU
# ==================================

DOCUMENT_TYPES = {
    "Giấy đề nghị vay vốn": [
        "giay de nghi vay von",
        "don de nghi vay von",
        "de nghi vay von"
    ],

    "CCCD": [
        "can cuoc cong dan",
        "can cuoc",
        "chung minh nhan dan",
        "so cccd"
    ],

    "Giấy tờ chứng minh thu nhập": [
        "doanh thu",
        "thu nhap",
        "chi phi",
        "loi nhuan",
        "bang luong"
    ],

    "Phương án sử dụng vốn": [
        "phuong an vay von",
        "phuong an su dung von",
        "muc dich vay von",
        "ke hoach su dung von"
    ],

    "Hồ sơ pháp lý tài sản bảo đảm": [
        "giay chung nhan quyen su dung dat",
        "so do",
        "so hong",
        "giay dang ky xe"
    ],

    "Chứng thư định giá tài sản": [
        "chung thu tham dinh gia",
        "chung thu dinh gia",
        "ket qua dinh gia tai san"
    ],

    "Báo cáo thông tin tín dụng CIC": [
        "bao cao cic",
        "thong tin tin dung",
        "trung tam thong tin tin dung"
    ],

    "Tờ trình đề xuất cấp tín dụng": [
        "to trinh de xuat cap tin dung",
        "to trinh cap tin dung",
        "de xuat cap tin dung"
    ],

    "Hợp đồng tín dụng": [
        "hop dong tin dung",
        "hop dong cho vay"
    ]
}


def identify_document_type(text):

    normalized = normalize_text(text)

    detected_types = []

    for document_type, keywords in DOCUMENT_TYPES.items():

        for keyword in keywords:

            if normalize_text(keyword) in normalized:

                detected_types.append(document_type)
                break

    if detected_types:
        return detected_types

    return ["Chưa nhận diện được"]

# ==========================================
# 3. HAM DOC PDF VA OCR
# ==========================================

def preprocess_ocr_image(pil_img, use_red_channel=False):
    w, h = pil_img.size
    max_side = max(w, h)

    if max_side < 2200:
        scale = 2200 / max_side
        pil_img = pil_img.resize(
            (int(w * scale), int(h * scale)),
            Image.Resampling.LANCZOS
        )

    if use_red_channel and pil_img.mode == "RGB":
        # Kenh Red giup lam sang nen hong/do cua So do, giu ro chu den
        r, _, _ = pil_img.split()
        gray = r
    else:
        gray = ImageOps.grayscale(pil_img)

    gray = ImageOps.autocontrast(gray, cutoff=2)
    gray = gray.filter(ImageFilter.SHARPEN)
    return gray


def preprocess_ocr_image(pil_img, mode="gray"):
    w, h = pil_img.size
    max_side = max(w, h)

    if max_side < 2200:
        scale = 2200 / max_side
        pil_img = pil_img.resize(
            (int(w * scale), int(h * scale)),
            Image.Resampling.LANCZOS
        )

    if mode == "red" and pil_img.mode == "RGB":
        r, _, _ = pil_img.split()
        gray = r
    elif mode == "green" and pil_img.mode == "RGB":
        _, g, _ = pil_img.split()
        gray = g
    else:
        gray = ImageOps.grayscale(pil_img)

    gray = ImageOps.autocontrast(gray, cutoff=2)
    gray = gray.filter(ImageFilter.SHARPEN)

    if mode == "bw_soft":
        gray = gray.point(lambda x: 255 if x > 150 else 0)
    elif mode == "bw_mid":
        gray = gray.point(lambda x: 255 if x > 125 else 0)
    elif mode == "bw_high":
        gray = gray.point(lambda x: 255 if x > 175 else 0)

    return gray


def scan_enhance_image(pil_img):
    # Cat bo vien le ngoai cung (3%) de giam nhieu mep trang
    w, h = pil_img.size
    margin_x = int(w * 0.03)
    margin_y = int(h * 0.03)
    if w > 2 * margin_x and h > 2 * margin_y:
        pil_img = pil_img.crop((margin_x, margin_y, w - margin_x, h - margin_y))

    gray = ImageOps.grayscale(pil_img)

    # Lam sang nen hoa van/mau nhe (tuong tu hieu ung scan tai lieu)
    bg = gray.filter(ImageFilter.GaussianBlur(radius=25))
    gray_vals = list(gray.getdata())
    bg_vals = list(bg.getdata())
    cleaned_vals = [
        min(255, max(0, int((g / (b + 1e-5)) * 225)))
        for g, b in zip(gray_vals, bg_vals)
    ]
    cleaned = Image.new("L", gray.size)
    cleaned.putdata(cleaned_vals)
    return ImageOps.autocontrast(cleaned, cutoff=2)


def preprocess_ocr_image(pil_img, mode="gray"):
    pil_img = scan_enhance_image(pil_img)
    w, h = pil_img.size
    max_side = max(w, h)

    if max_side < 1600:
        scale = 1600 / max_side
        pil_img = pil_img.resize(
            (int(w * scale), int(h * scale)),
            Image.Resampling.BILINEAR
        )

    if mode == "red" and pil_img.mode == "RGB":
        r, _, _ = pil_img.split()
        gray = r
    elif mode == "green" and pil_img.mode == "RGB":
        _, g, _ = pil_img.split()
        gray = g
    else:
        gray = ImageOps.grayscale(pil_img)

    gray = ImageOps.autocontrast(gray, cutoff=2)
    gray = gray.filter(ImageFilter.SHARPEN)

    if mode == "bw_soft":
        gray = gray.point(lambda x: 255 if x > 150 else 0)

    return gray


def _run_tesseract_candidate(pil_img, angle, mode, psm):
    rotated = pil_img.rotate(angle, expand=True) if angle != 0 else pil_img
    processed = preprocess_ocr_image(rotated, mode=mode)

    data = pytesseract.image_to_data(
        processed,
        lang="vie+eng",
        config=f"--oem 1 --psm {psm}",
        output_type=pytesseract.Output.DICT
    )

    words = []
    confidences = []
    good_tokens = 0

    for i, word in enumerate(data["text"]):
        word = word.strip()
        try:
            confidence = float(data["conf"][i])
        except:
            confidence = -1

        if word and confidence >= 35:
            words.append({
                "key": (
                    data["block_num"][i],
                    data["par_num"][i],
                    data["line_num"][i]
                ),
                "word": word
            })
            confidences.append(confidence)

            if re.search(r"[A-Za-zÀ-ỹ0-9]{2,}", word):
                good_tokens += 1

    if good_tokens < 5 or not confidences:
        return "", -1

    average_confidence = sum(confidences) / len(confidences)
    score = average_confidence * (1 + min(good_tokens, 80) / 35)

    lines = {}
    for item in words:
        key = item["key"]
        if key not in lines:
            lines[key] = []
        lines[key].append(item["word"])

    candidate_text = "\n".join(
        " ".join(line_words)
        for line_words in lines.values()
    )
    return candidate_text, score


def read_pdf_page(page):

    # 1. Doc PDF dang van ban
    text = page.get_text("text")

    if len(text.strip()) >= 30:
        return text, "PDF văn bản"

    # 2. Chuyen trang PDF thanh anh o muc DPI can bang toc do va do net
    pix = page.get_pixmap(
        matrix=fitz.Matrix(220 / 72, 220 / 72),
        alpha=False
    )

    image = Image.frombytes(
        "RGB",
        [pix.width, pix.height],
        pix.samples
    )

    best_text = ""
    best_score = -1
    best_info = ""

    # 3. Nhanh: thu cac truong hop pho bien nhat truoc
    fast_combos = [
        (0, "scan", 6),
        (0, "gray", 6),
        (0, "red", 6),
        (90, "scan", 6),
        (270, "scan", 6),
    ]

    for angle, mode, psm in fast_combos:
        cand_text, score = _run_tesseract_candidate(image, angle, mode, psm)
        if score > best_score and cand_text.strip():
            best_score = score
            best_text = cand_text
            best_info = f"OCR - xoay {angle} độ - {mode} - PSM {psm}"

    # Neu da doc ro (diem cao) thi dung luon, khong chay them cho do ton thoi gian
    if best_score >= 65 and best_text.strip():
        return best_text, best_info

    # 4. Du phong: chi chay khi trang chua ro hoac bi xoay nguoc / nen kho doc
    fallback_combos = [
        (180, "gray", 6),
        (90, "red", 6),
        (270, "red", 6),
        (0, "bw_soft", 11),
        (90, "bw_soft", 11),
        (270, "bw_soft", 11),
        (0, "bw_mid", 6),
        (0, "bw_high", 11),
        (90, "green", 6),
        (270, "green", 6),
    ]

    for angle, mode, psm in fallback_combos:
        cand_text, score = _run_tesseract_candidate(image, angle, mode, psm)
        if score > best_score and cand_text.strip():
            best_score = score
            best_text = cand_text
            best_info = f"OCR - xoay {angle} độ - {mode} - PSM {psm}"
    if best_text.strip():
        return best_text, best_info

    return "", "OCR không nhận diện được"



# ==========================================
# 4. HAM TIM DU LIEU THEO NHAN
# ==========================================

def find_line(lines, keywords):

    for line in lines:
        normalized = normalize_text(line)

        for keyword in keywords:
            if keyword in normalized:
                return line

    return None


def extract_money(line):

    if not line or ":" not in line:
        return None

    value = line.split(":", 1)[1].strip()

    match = re.match(
        r"^\s*(\d[\d., ]*)",
        value
    )

    if not match:
        return None

    number_text = match.group(1).strip()

    digits = re.sub(r"[., ]", "", number_text)

    if not digits or not digits.isdigit():
        return None

    if not re.fullmatch(
        r"\d{1,3}(?:[.,]\d{3})+|\d+",
        number_text
    ):
        return None

    return int(digits)


def norm_with_map(text):
    norm_chars = []
    index_map = []

    for idx, ch in enumerate(text):
        if ch in ("Đ", "đ"):
            norm_chars.append("d")
            index_map.append(idx)
            continue

        decomposed = unicodedata.normalize("NFD", ch)
        for d_ch in decomposed:
            if unicodedata.category(d_ch) != "Mn":
                norm_chars.append(d_ch.lower())
                index_map.append(idx)

    return "".join(norm_chars), index_map


def cut_between(text, start_patterns, end_patterns):
    norm_text, idx_map = norm_with_map(text)

    start_pos = -1
    for pat in start_patterns:
        m = re.search(pat, norm_text)
        if m:
            start_pos = m.end()
            break

    if start_pos == -1 or start_pos >= len(idx_map):
        return None

    end_pos = len(norm_text)
    for pat in end_patterns:
        m = re.search(pat, norm_text[start_pos:])
        if m:
            cand = start_pos + m.start()
            if cand < end_pos:
                end_pos = cand

    orig_start = idx_map[start_pos]
    orig_end = (
        idx_map[end_pos - 1] + 1
        if 0 < end_pos <= len(idx_map)
        else len(text)
    )

    val = text[orig_start:orig_end]
    val = re.sub(r"^[\s:./\-–]+|[\s,;]+$", "", val).strip()
    return val if val else None


def _clean_cccd_field_val(val):
    if not val:
        return None
    s = re.sub(r"\s+", " ", str(val)).strip(" .,:;|/-–—<>*")
    # Loại các mảnh nhãn tiếng Anh/Việt dư thừa ở đầu hoặc cuối
    s = re.sub(
        r"^(?:place\s+of\s+(?:origin|residence)|date\s+of\s+birth|sex|nationality|que\s*quan|noi\s*thuong\s*tru|ngay\s*sinh|gioi\s*tinh|quoc\s*tich)\s*[:/\-]?\s*",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip(" .,:;|/-–—")
    return s if s else None


def extract_cccd_data(text):
    cleaned_input = clean_ocr_spelling(text or "")
    lines = [
        re.sub(r"\s+", " ", ln).strip()
        for ln in cleaned_input.splitlines()
        if ln.strip()
    ]
    full_text = "\n".join(lines)
    norm_full, _ = norm_with_map(full_text)

    data = {
        "Họ và tên": None,
        "Số CCCD": None,
        "Ngày sinh": None,
        "Giới tính": None,
        "Quốc tịch": None,
        "Quê quán": None,
        "Nơi thường trú": None,
        "Ngày cấp": None,
        "Cơ quan cấp": None,
    }

    # 1. Số CCCD (12 chữ số)
    for idx, ln in enumerate(lines):
        norm_ln, _ = norm_with_map(ln)
        if any(k in norm_ln for k in ["cccd", "can cuoc", "cmnd", "so", "no", "idvnm", "1dvnm"]):
            digits = re.sub(r"\D", "", ln)
            m12 = re.search(r"\d{12}", digits)
            if m12:
                data["Số CCCD"] = m12.group(0)
                break
            if idx + 1 < len(lines):
                next_digits = re.sub(r"\D", "", lines[idx + 1])
                m12_next = re.search(r"\d{12}", next_digits)
                if m12_next:
                    data["Số CCCD"] = m12_next.group(0)
                    break

    if not data["Số CCCD"]:
        for m in re.finditer(r"(?<!\d)(\d[\d\s.\-⁄/]{10,22}\d)(?!\d)", full_text):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) == 12:
                data["Số CCCD"] = digits
                break

    # 2. Họ và tên (lọc tiền tố rác như PS dính trước tên)
    for i, ln in enumerate(lines):
        val = cut_between(
            ln,
            [r"ho\s*(va|&)?\s*ten", r"full\s*name", r"\bten\b"],
            [r"ngay\s*sinh", r"date\s*of\s*birth", r"gioi\s*tinh", r"\n"]
        )
        if val and len(val) >= 3 and not re.fullmatch(r"\d+", val):
            cand = _clean_cccd_field_val(val)
            if cand and not re.search(r"can\s*cuoc\s*cong\s*dan|cong\s*hoa\s*xa\s*hoi", normalize_text(cand)):
                data["Họ và tên"] = cand
                break

        norm_ln, _ = norm_with_map(ln)
        if re.search(r"ho\s*(va|&)?\s*ten|full\s*name", norm_ln) and i + 1 < len(lines):
            nxt = _clean_cccd_field_val(lines[i + 1])
            norm_nxt, _ = norm_with_map(nxt or "")
            if nxt and len(nxt) >= 3 and not re.search(r"ngay\s*sinh|gioi\s*tinh|quoc\s*tich|date\s*of\s*birth", norm_nxt):
                data["Họ và tên"] = nxt
                break

    # 3. Ngày sinh
    m_dob = re.search(
        r"(?:ngay\s*sinh|date\s*of\s*birth|sinh\s*ngay)[^\d]{0,22}(\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{2,4})",
        norm_full
    )
    if m_dob:
        data["Ngày sinh"] = re.sub(r"\s+", "", m_dob.group(1))

    # 4. Giới tính
    m_sex = re.search(r"(?:gioi\s*tinh|sex)[^a-z0-9]{0,16}\b(nam|nu)\b", norm_full)
    if m_sex:
        data["Giới tính"] = "Nam" if m_sex.group(1) == "nam" else "Nữ"

    # 5. Quốc tịch
    val_nat = cut_between(
        full_text,
        [r"quoc\s*tich", r"nationality"],
        [r"que\s*quan", r"noi\s*thuong\s*tru", r"place\s*of\s*origin", r"\n"]
    )
    cleaned_nat = _clean_cccd_field_val(val_nat)
    if cleaned_nat and len(cleaned_nat) <= 30:
        data["Quốc tịch"] = "Việt Nam" if "viet nam" in normalize_text(cleaned_nat) else cleaned_nat
    elif "viet nam" in norm_full and ("quoc tich" in norm_full or "nationality" in norm_full):
        data["Quốc tịch"] = "Việt Nam"

    # 6. Quê quán (nếu dòng bị ngắt, nối thêm dòng địa danh kế tiếp nếu không phải nhãn mới)
    for idx, ln in enumerate(lines):
        n_ln, _ = norm_with_map(ln)
        if "que quan" in n_ln or "place of origin" in n_ln:
            val_pob = cut_between(
                ln,
                [r"que\s*quan", r"place\s*of\s*origin"],
                [r"noi\s*thuong\s*tru", r"place\s*of\s*residence"]
            )
            pob_parts = []
            if val_pob:
                pob_parts.append(val_pob)
            if idx + 1 < len(lines):
                n_next, _ = norm_with_map(lines[idx + 1])
                if not re.search(r"noi\s*thuong\s*tru|place\s*of\s*residence|ngay\s*sinh|gioi\s*tinh|quoc\s*tich", n_next):
                    pob_parts.append(lines[idx + 1])
            merged_pob = _clean_cccd_field_val(", ".join(pob_parts))
            if merged_pob:
                data["Quê quán"] = merged_pob
            break

    # 7. Nơi thường trú (nối dòng địa danh tiếp theo nếu bị bẻ dòng)
    for idx, ln in enumerate(lines):
        n_ln, _ = norm_with_map(ln)
        if "noi thuong tru" in n_ln or "place of residence" in n_ln:
            val_por = cut_between(
                ln,
                [r"noi\s*thuong\s*tru", r"place\s*of\s*residence"],
                [r"ngay\s*cap", r"co\s*quan\s*cap", r"co\s*gia\s*tri"]
            )
            por_parts = []
            if val_por:
                por_parts.append(val_por)
            if idx + 1 < len(lines):
                n_next, _ = norm_with_map(lines[idx + 1])
                if not re.search(r"ngay\s*cap|co\s*quan\s*cap|co\s*gia\s*tri|date\s*of\s*issue|idvnm", n_next):
                    por_parts.append(lines[idx + 1])
            merged_por = _clean_cccd_field_val(", ".join(por_parts))
            if merged_por:
                data["Nơi thường trú"] = merged_por
            break

    # 8. Ngày cấp
    m_doi = re.search(
        r"(?:ngay\s*cap|date\s*of\s*issue|date,\s*month,\s*year|thang,\s*nam)[^\d]{0,22}(\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{4})",
        norm_full
    )
    if m_doi:
        data["Ngày cấp"] = re.sub(r"\s+", "", m_doi.group(1))

    # 9. Cơ quan cấp
    val_auth = cut_between(
        full_text,
        [r"co\s*quan\s*cap", r"noi\s*cap"],
        [r"\n"]
    )
    cleaned_auth = _clean_cccd_field_val(val_auth)
    if cleaned_auth:
        data["Cơ quan cấp"] = cleaned_auth
    elif "cuc canh sat" in norm_full:
        data["Cơ quan cấp"] = "Cục Cảnh sát QLHC về TTXH"

    # Bổ sung từ vùng MRZ mặt sau CCCD nếu còn thiếu trường
    compact_lines = [re.sub(r"\s+", "", ln).upper() for ln in lines]
    for idx, cln in enumerate(compact_lines):
        if any(tag in cln for tag in ["IDVNM", "1DVNM", "DVNM"]):
            m_id = re.search(r"(?:I|1)?DVNM\d{9}(\d{12})", cln) or re.search(r"(\d{12})", cln)
            if m_id and not data["Số CCCD"]:
                data["Số CCCD"] = m_id.group(1)

            if idx + 1 < len(compact_lines):
                line2 = compact_lines[idx + 1]
                m_l2 = re.match(r"(\d{2})(\d{2})(\d{2})\d([MF])", line2)
                if m_l2:
                    yy, mm, dd, sex_ch = m_l2.groups()
                    year_prefix = "19" if int(yy) > 30 else "20"
                    if not data["Ngày sinh"]:
                        data["Ngày sinh"] = f"{dd}/{mm}/{year_prefix}{yy}"
                    if not data["Giới tính"]:
                        data["Giới tính"] = "Nam" if sex_ch == "M" else "Nữ"
                    if not data["Quốc tịch"]:
                        data["Quốc tịch"] = "Việt Nam"

            if idx + 2 < len(compact_lines):
                line3 = compact_lines[idx + 2]
                if "<<" in line3 and not data["Họ và tên"]:
                    raw_name = re.sub(r"\s+", " ", line3.replace("<", " ")).strip()
                    if len(raw_name) >= 3:
                        data["Họ và tên"] = raw_name

    if not data["Số CCCD"]:
        for cln in compact_lines:
            m_tail = re.search(r"(\d{12})<<", cln)
            if m_tail:
                data["Số CCCD"] = m_tail.group(1)
                break

    return data

    # 1. So CCCD (12 chu so)
    for idx, ln in enumerate(lines):
        norm_ln, _ = norm_with_map(ln)
        if any(k in norm_ln for k in ["cccd", "can cuoc", "cmnd", "so", "no"]):
            digits = re.sub(r"\D", "", ln)
            m12 = re.search(r"\d{12}", digits)
            if m12:
                data["Số CCCD"] = m12.group(0)
                break
            if idx + 1 < len(lines):
                next_digits = re.sub(r"\D", "", lines[idx + 1])
                m12_next = re.search(r"\d{12}", next_digits)
                if m12_next:
                    data["Số CCCD"] = m12_next.group(0)
                    break

    if not data["Số CCCD"]:
        for m in re.finditer(r"(?<!\d)(\d[\d\s.\-⁄/]{10,22}\d)(?!\d)", full_text):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) == 12:
                data["Số CCCD"] = digits
                break

    # 2. Ho va ten
    for i, ln in enumerate(lines):
        val = cut_between(
            ln,
            [r"ho\s*(va|&)?\s*ten", r"full\s*name", r"\bten\b"],
            [r"ngay\s*sinh", r"date\s*of\s*birth", r"gioi\s*tinh"]
        )
        if val and len(val) >= 3 and not re.fullmatch(r"\d+", val):
            data["Họ và tên"] = val.strip(" .…")
            break

        norm_ln, _ = norm_with_map(ln)
        if re.search(r"ho\s*(va|&)?\s*ten", norm_ln) and i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            norm_nxt, _ = norm_with_map(nxt)
            if nxt and not re.search(r"ngay\s*sinh|gioi\s*tinh|quoc\s*tich", norm_nxt):
                data["Họ và tên"] = nxt.strip(" .…")
                break

    # 3. Ngay sinh (ho tro ca truong hop OCR tach/nham ky tu ngay thang nam)
    m_dob = re.search(
        r"(?:ngay\s*sinh|date\s*of\s*birth|sinh\s*ngay)[^\d]{0,18}(\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{2,4})",
        norm_full
    )
    if m_dob:
        data["Ngày sinh"] = re.sub(r"\s+", "", m_dob.group(1))

    # 4. Gioi tinh
    m_sex = re.search(r"(?:gioi\s*tinh|sex)[^a-z0-9]{0,12}\b(nam|nu)\b", norm_full)
    if m_sex:
        data["Giới tính"] = "Nam" if m_sex.group(1) == "nam" else "Nữ"

    # 5. Quoc tich
    val_nat = cut_between(
        full_text,
        [r"quoc\s*tich", r"nationality"],
        [r"que\s*quan", r"noi\s*thuong\s*tru", r"place\s*of\s*origin", r"\n"]
    )
    if val_nat:
        data["Quốc tịch"] = val_nat
    elif "viet nam" in norm_full and "quoc tich" in norm_full:
        data["Quốc tịch"] = "Việt Nam"

    # 6. Que quan
    val_pob = cut_between(
        full_text,
        [r"que\s*quan", r"place\s*of\s*origin"],
        [r"noi\s*thuong\s*tru", r"place\s*of\s*residence", r"co\s*gia\s*tri", r"\n"]
    )
    if val_pob:
        data["Quê quán"] = val_pob

    # 7. Noi thuong tru
    val_por = cut_between(
        full_text,
        [r"noi\s*thuong\s*tru", r"place\s*of\s*residence"],
        [r"ngay\s*cap", r"co\s*quan\s*cap", r"co\s*gia\s*tri", r"\n"]
    )
    if val_por:
        data["Nơi thường trú"] = val_por

    # 8. Ngay cap
    m_doi = re.search(
        r"(?:ngay\s*cap|date\s*of\s*issue)[^\d]{0,18}(\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{4})",
        norm_full
    )
    if m_doi:
        data["Ngày cấp"] = re.sub(r"\s+", "", m_doi.group(1))

    # 9. Co quan cap
    val_auth = cut_between(
        full_text,
        [r"co\s*quan\s*cap", r"noi\s*cap"],
        [r"\n"]
    )
    if val_auth:
        data["Cơ quan cấp"] = val_auth
    elif "cuc canh sat" in norm_full:
        data["Cơ quan cấp"] = "Cục Cảnh sát QLHC về TTXH"

# Bo sung trich xuat tu vung MRZ mat sau CCCD (chap nhan ca truong hop OCR doc nham I -> 1)
    compact_lines = [re.sub(r"\s+", "", ln).upper() for ln in lines]
    for idx, cln in enumerate(compact_lines):
        if "IDVNM" in cln or "1DVNM" in cln or "DVNM" in cln:
            m_id = re.search(r"(?:I|1)?DVNM\d{9}(\d{12})", cln)
            if not m_id:
                m_id = re.search(r"(\d{12})", cln)
            if m_id and not data["Số CCCD"]:
                data["Số CCCD"] = m_id.group(1)

            if idx + 1 < len(compact_lines):
                line2 = compact_lines[idx + 1]
                m_l2 = re.match(r"(\d{2})(\d{2})(\d{2})\d([MF])", line2)
                if m_l2:
                    yy, mm, dd, sex_ch = m_l2.groups()
                    year_prefix = "19" if int(yy) > 30 else "20"
                    if not data["Ngày sinh"]:
                        data["Ngày sinh"] = f"{dd}/{mm}/{year_prefix}{yy}"
                    if not data["Giới tính"]:
                        data["Giới tính"] = "Nam" if sex_ch == "M" else "Nữ"

            if idx + 2 < len(compact_lines):
                line3 = compact_lines[idx + 2]
                if "<<" in line3 and not data["Họ và tên"]:
                    raw_name = line3.replace("<", " ").strip()
                    raw_name = re.sub(r"\s+", " ", raw_name)
                    if len(raw_name) >= 3:
                        data["Họ và tên"] = raw_name

    # Neu dong chua 12 so co duoi <<4 (vd: 154091002627<<4) thi cung lay So CCCD
    if not data["Số CCCD"]:
        for cln in compact_lines:
            m_tail = re.search(r"(\d{12})<<", cln)
            if m_tail:
                data["Số CCCD"] = m_tail.group(1)
                break
            m_id = re.search(r"IDVNM\d{9}(\d{12})", cln)
            if not m_id:
                m_id = re.search(r"(\d{12})", cln)
            if m_id and not data["Số CCCD"]:
                data["Số CCCD"] = m_id.group(1)

            if idx + 1 < len(compact_lines):
                line2 = compact_lines[idx + 1]
                m_l2 = re.match(r"(\d{2})(\d{2})(\d{2})\d([MF])", line2)
                if m_l2:
                    yy, mm, dd, sex_ch = m_l2.groups()
                    year_prefix = "19" if int(yy) > 30 else "20"
                    if not data["Ngày sinh"]:
                        data["Ngày sinh"] = f"{dd}/{mm}/{year_prefix}{yy}"
                    if not data["Giới tính"]:
                        data["Giới tính"] = "Nam" if sex_ch == "M" else "Nữ"

            if idx + 2 < len(compact_lines):
                line3 = compact_lines[idx + 2]
                if "<<" in line3 and not data["Họ và tên"]:
                    raw_name = line3.replace("<", " ").strip()
                    raw_name = re.sub(r"\s+", " ", raw_name)
                    if len(raw_name) >= 3:
                        data["Họ và tên"] = raw_name

    # Bo sung ngay cap dang "Date, month, year: 05/10/2022"
    if not data["Ngày cấp"]:
        m_dmy = re.search(
            r"(?:thang,\s*nam|date,\s*month,\s*year)[^\d]{0,15}(\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{4})",
            norm_full
        )
        if m_dmy:
            data["Ngày cấp"] = re.sub(r"\s+", "", m_dmy.group(1))

    return data


def extract_land_certificate_data(text):
    lines = [
        re.sub(r"\s+", " ", ln).strip()
        for ln in text.splitlines()
        if ln.strip()
    ]
    full_text = "\n".join(lines)
    norm_full, _ = norm_with_map(full_text)

    data = {
        "Người sử dụng đất": None,
        "Số CCCD của người sử dụng": None,
        "Số thửa đất": None,
        "Tờ bản đồ": None,
        "Diện tích": None,
        "Loại đất": None,
        "Thời hạn sử dụng": None,
        "Hình thức sử dụng": None,
        "Địa chỉ thửa đất": None,
        "Số phát hành giấy chứng nhận": None,
        "Số vào sổ cấp giấy chứng nhận": None,
    }

    # Nguoi su dung dat: uu tien dong chua Ong/Ba + ho ten (tranh lay nham dong tieu de muc 1)
    for ln in lines:
        norm_ln, _ = norm_with_map(ln)
        if re.search(r"\b(?:ong|ba)\b", norm_ln) and not norm_ln.startswith("1 "):
            m_person = re.search(
                r"(?:ong|ba)\s+[A-Za-zÀ-ỹ]+(?:\s+[A-Za-zÀ-ỹ]+){1,4}",
                ln,
                flags=re.IGNORECASE
            )
            if m_person:
                cleaned_person = re.sub(r"\s+", " ", m_person.group(0)).strip(" ,;:")
                if "chu so huu" not in normalize_text(cleaned_person):
                    data["Người sử dụng đất"] = cleaned_person
                    break

    if not data["Người sử dụng đất"]:
        val_owner = cut_between(
            full_text,
            [r"ong\s*/?\s*ba", r"\bchu\s*su\s*dung\b"],
            [r"cccd", r"cmnd", r"nam\s*sinh", r"dia\s*chi", r"\n"]
        )
        if val_owner and "chu so huu tai san" not in normalize_text(val_owner):
            data["Người sử dụng đất"] = val_owner

    # So CCCD cua nguoi su dung (bat du 12 chu so)
    m_cccd = re.search(
        r"(?:cccd|cmnd|dinh\s*danh)[^\d]{0,12}(\d{12})",
        norm_full
    )
    if m_cccd:
        data["Số CCCD của người sử dụng"] = m_cccd.group(1)
    else:
        m_any_12 = re.search(r"(?<!\d)(\d{12})(?!\d)", norm_full)
        if m_any_12:
            data["Số CCCD của người sử dụng"] = m_any_12.group(1)

    # So thua dat
    m_parcel = re.search(
        r"(?:thua\s*dat\s*so|so\s*thua)[:\s.\-]*(\d+[A-Za-z0-9/-]*)",
        norm_full
    )
    if m_parcel:
        data["Số thửa đất"] = m_parcel.group(1)

    # To ban do: chi lay khi co so cu sau "to ban do" (tranh bat nham chu "dien")
    m_map = re.search(
        r"(?:to\s*ban\s*do\s*so|to\s*ban\s*do|so\s*to)[:\s.\-]*(\d+[A-Za-z0-9/-]*)",
        norm_full
    )
    if m_map:
        data["Tờ bản đồ"] = m_map.group(1)

    # Dien tich
    m_area = re.search(
        r"(?:dien\s*tich)[:\s.\-]*(\d{1,4}(?:[.,]\d{1,2})?)",
        norm_full
    )
    if m_area:
        data["Diện tích"] = f"{m_area.group(1)} m²"
    else:
        m_area_loose = re.search(r"(\d{1,4}[.,]\d{1,2})\s*m\s*2?", norm_full)
        if m_area_loose:
            data["Diện tích"] = f"{m_area_loose.group(1)} m²"

    # Loai dat: uu tien nhan dien chuan khi co "dat o tai do"
    if "dat o tai do" in norm_full:
        data["Loại đất"] = "Đất ở tại đô thị"
    else:
        val_land_type = cut_between(
            full_text,
            [r"muc\s*dich\s*su\s*dung\s*dat[:\s]*", r"loai\s*dat[:\s]*"],
            [r"thoi\s*han", r"hinh\s*thuc", r"dia\s*chi", r"\n"]
        )
        if val_land_type and len(val_land_type) <= 60:
            data["Loại đất"] = val_land_type

    # Thoi han su dung
    if re.search(r"thoi\s*han\s*su\s*dung[^\n]{0,20}\blau\b", norm_full):
        data["Thời hạn sử dụng"] = "Lâu dài"
    else:
        val_term = cut_between(
            full_text,
            [r"thoi\s*han\s*su\s*dung[:\s]*"],
            [r"hinh\s*thuc", r"nguon\s*goc", r"dia\s*chi", r"\n"]
        )
        if val_term and len(val_term) <= 50:
            data["Thời hạn sử dụng"] = val_term

    # Hinh thuc su dung: uu tien giu nguyen cum day du neu co "su dung chung cua vo va chong"
    val_form = cut_between(
        full_text,
        [r"hinh\s*thuc\s*su\s*dung(?:\s*dat)?[:\s]*"],
        [r"muc\s*dich", r"thoi\s*han", r"dia\s*chi", r"\n"]
    )
    if val_form and len(val_form) <= 80:
        data["Hình thức sử dụng"] = val_form
    elif "su dung chung cua vo va chong" in norm_full:
        data["Hình thức sử dụng"] = "Sử dụng chung của vợ và chồng"
    elif "su dung chung" in norm_full:
        data["Hình thức sử dụng"] = "Sử dụng chung"

    # Dia chi thua dat
    val_addr = cut_between(
        full_text,
        [r"dia\s*chi(?:\s*thua\s*dat)?[:\s]*"],
        [r"3\.\s*thong\s*tin", r"thong\s*tin\s*tai\s*san", r"dak\s*lak,\s*ngay", r"\n"]
    )
    if val_addr:
        data["Địa chỉ thửa đất"] = val_addr.strip(" ,;")

    # So phat hanh giay chung nhan
    m_serial = re.search(
        r"(?:so\s*phat\s*hanh|so\s*seri|seri)[:\s.\-]*([A-Z]{1,4}\s*\d{5,8}|\d{6,10})",
        full_text,
        flags=re.IGNORECASE
    )
    if m_serial:
        data["Số phát hành giấy chứng nhận"] = re.sub(r"\s+", " ", m_serial.group(1)).strip()

    # So vao so cap giay chung nhan: chi lay khi co ma so thuc su sau "so vao so" hoac "cn."
    m_book = re.search(
        r"(?:so\s*vao\s*so(?:\s*cap\s*gcn)?|cn\.)[:\s.\-]*([A-Za-z0-9./-]{3,})",
        norm_full
    )
    if m_book:
        cand_book = m_book.group(1).strip(".")
        if cand_book.lower() != "cap":
            data["Số vào sổ cấp giấy chứng nhận"] = cand_book

    return data


def extract_credit_data(text):

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    data = {}

    name_line = find_line(lines, ["ten:"])

    if name_line and ":" in name_line:
        data["Họ tên"] = name_line.split(":", 1)[1].strip()
    else:
        data["Họ tên"] = None

    cccd_line = find_line(
        lines,
        ["cccd:", "occd:", "cmnd:"]
    )

    cccd = None

    if cccd_line:
        digits = re.sub(r"\D", "", cccd_line)

        if len(digits) == 12:
            cccd = digits

    data["CCCD"] = cccd

    date_line = find_line(lines, ["ngay cap"])

    date_value = None

    if date_line:
        match = re.search(
            r"\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b",
            date_line
        )

        if match:
            date_value = match.group(0)

    data["Ngày cấp"] = date_value

    financial_fields = {
        "Doanh thu": ["doanh thu"],
        "Chi phí": ["chi phi"],
        "Trả lãi ngân hàng": ["tra lai ngan hang"],
        "Lợi nhuận": ["loi nhuan"],
        "Giá trị tài sản": ["gia tri"],
        "Vốn tự có": ["von tu co"],
        "Số tiền vay": [
            "tien vay von",
            "so tien vay",
            "so tien de nghi vay",
            "so tien de xuat cap tin dung",
            "so tien cap tin dung",
            "de xuat cho vay"
        ]
    }

    for field, keywords in financial_fields.items():

        line = find_line(lines, keywords)

        data[field] = extract_money(line)

    purpose_line = None

    for line in lines:

        normalized_line = normalize_text(line)

        if any(keyword in normalized_line for keyword in [
            "mua dat",
            "mua nha",
            "sua nha",
            "kinh doanh"
        ]):
            purpose_line = line.strip()
            break

    if purpose_line:
        data["Phương án vay vốn"] = purpose_line.strip()
    else:
        data["Phương án vay vốn"] = None

    # Bo sung bat nhanh cho cac mau OCR bi loi dau/ky tu
    norm_full, _ = norm_with_map(text)
    if not data.get("Họ tên"):
        for ln in lines:
            n_ln, _ = norm_with_map(ln)
            if re.search(r"\b(?:ten|ho\s*(?:va)?\s*ten)\b", n_ln) and ":" in ln:
                cand_name = ln.split(":", 1)[1]
                cand_name = re.sub(r"[=\-—_|]+.*$", "", cand_name).strip(" .:")
                if len(cand_name) >= 3:
                    data["Họ tên"] = cand_name
                    break

    if not data.get("CCCD"):
        m_cccd_any = re.search(r"(?:cccd|ccd|cmnd|dinh\s*danh)[^\d]{0,12}(\d{12})", norm_full)
        if m_cccd_any:
            data["CCCD"] = m_cccd_any.group(1)

    money_loose_map = {
        "Doanh thu": r"(?:doanh\s*thu)[^\d]{0,20}(\d[\d., ]{4,})",
        "Chi phí": r"(?:chi\s*phi)[^\d]{0,20}(\d[\d., ]{4,})",
        "Trả lãi ngân hàng": r"(?:tra\s*lai(?:\s*ngan\s*hang)?)[^\d]{0,20}(\d[\d., ]{4,})",
        "Lợi nhuận": r"(?:loi\s*nhuan|\bloi\b)[^\d]{0,20}(\d[\d., ]{4,})",
        "Vốn tự có": r"(?:von\s*tu\s*co|tu\s*co)[^\d]{0,20}(\d[\d., ]{4,})",
        "Số tiền vay": r"(?:so\s*tien\s*vay(?:\s*von)?|tien\s*vay\s*von|de\s*xuat\s*cho\s*vay)[^\d]{0,20}(\d[\d., ]{4,})",
    }
    for f_key, pat in money_loose_map.items():
        if data.get(f_key) is None:
            m_val = re.search(pat, norm_full)
            if m_val:
                digits = re.sub(r"\D", "", m_val.group(1))
                if digits.isdigit() and len(digits) >= 5:
                    data[f_key] = int(digits)

    if not data.get("Giá trị tài sản"):
        m_asset = re.search(r"(?:gia\s*tri(?:\s*tai\s*san)?|\btri\b)[^\d]{0,20}(\d[\d., ]{4,})", norm_full)
        if m_asset:
            digits = re.sub(r"\D", "", m_asset.group(1))
            if digits.isdigit() and len(digits) >= 5:
                data["Giá trị tài sản"] = int(digits)

    if not data.get("Phương án vay vốn"):
        for ln in lines:
            n_ln, _ = norm_with_map(ln)
            if any(k in n_ln for k in ["phuong an", "muc dich", "mua dat", "mua nha", "kinh doanh"]):
                if ":" in ln:
                    data["Phương án vay vốn"] = ln.split(":", 1)[1].strip(" .:-")
                else:
                    data["Phương án vay vốn"] = ln.strip()
                break

    return data


def extract_business_reg_data(text):
    lines = [
        re.sub(r"\s+", " ", ln).strip()
        for ln in text.splitlines()
        if ln.strip()
    ]
    full_text = "\n".join(lines)
    norm_full, _ = norm_with_map(full_text)

    data = {
        "Mã số hộ kinh doanh": None,
        "Tên hộ kinh doanh": None,
        "Chủ hộ kinh doanh": None,
        "Số CCCD chủ hộ": None,
        "Địa chỉ trụ sở": None,
        "Ngành nghề kinh doanh": None,
        "Mã ngành": None,
        "Vốn kinh doanh": None,
        "Ngày đăng ký": None,
    }

    m_code = re.search(r"(?:ma\s*so\s*ho\s*kinh\s*doanh|ma\s*so\s*doanh\s*nghiep|mst)[^\d]{0,15}(\d{10,13})", norm_full)
    if m_code:
        data["Mã số hộ kinh doanh"] = m_code.group(1)

    m_reg_date = re.search(r"(?:dang\s*ky\s*lan\s*dau,\s*ngay|ngay\s*dang\s*ky|ngay\s*cap)[^\n]{0,35}", norm_full)
    if m_reg_date:
        d_match = re.search(r"\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{4}|\d{1,2}\s*thang\s*\d{1,2}\s*nam\s*\d{4}", m_reg_date.group(0))
        if d_match:
            data["Ngày đăng ký"] = re.sub(r"\s+", " ", d_match.group(0)).strip()

    for idx, ln in enumerate(lines):
        n_ln, _ = norm_with_map(ln)
        if "ten ho kinh doanh" in n_ln and ":" in ln:
            val = ln.split(":", 1)[1].strip(" .|")
            if val:
                data["Tên hộ kinh doanh"] = val
                break
        if "ho kinh doanh" in n_ln and not data["Tên hộ kinh doanh"] and len(ln) >= 10:
            data["Tên hộ kinh doanh"] = ln.strip(" .|")
            break

    for idx, ln in enumerate(lines):
        n_ln, _ = norm_with_map(ln)
        if re.search(r"\b(?:ho\s*(?:va)?\s*ten|chu\s*ho)\b", n_ln) and ":" in ln:
            val = ln.split(":", 1)[1].strip(" .|")
            if val and len(val) >= 3:
                data["Chủ hộ kinh doanh"] = val
                break

    m_owner_cccd = re.search(r"(?:so\s*dinh\s*danh\s*ca\s*nhan|cccd|cmnd)[^\d]{0,15}(\d{12})", norm_full)
    if m_owner_cccd:
        data["Số CCCD chủ hộ"] = m_owner_cccd.group(1)
    elif data["Mã số hộ kinh doanh"] and len(data["Mã số hộ kinh doanh"]) == 12:
        data["Số CCCD chủ hộ"] = data["Mã số hộ kinh doanh"]

    for ln in lines:
        n_ln, _ = norm_with_map(ln)
        if ("tru so" in n_ln or "dia chi" in n_ln) and ":" in ln:
            val = ln.split(":", 1)[1].strip(" .|")
            if len(val) >= 6:
                data["Địa chỉ trụ sở"] = val
                break

    for idx, ln in enumerate(lines):
        n_ln, _ = norm_with_map(ln)
        if "nganh" in n_ln and "kinh doanh" in n_ln:
            if ":" in ln and len(ln.split(":", 1)[1].strip()) >= 4:
                data["Ngành nghề kinh doanh"] = ln.split(":", 1)[1].strip(" .|")
                break
            if idx + 1 < len(lines):
                nxt = lines[idx + 1].strip(" .|")
                if not normalize_text(nxt).startswith("ten nganh") and len(nxt) >= 4:
                    data["Ngành nghề kinh doanh"] = nxt
                    break
                if idx + 2 < len(lines):
                    data["Ngành nghề kinh doanh"] = lines[idx + 2].strip(" .|")
                    break

    m_cap = re.search(r"von\s*kinh\s*doanh[^\d]{0,30}(\d[\d., ]{4,})", norm_full)
    if m_cap:
        digits = re.sub(r"\D", "", m_cap.group(1))
        if digits.isdigit() and len(digits) >= 5:
            data["Vốn kinh doanh"] = int(digits)

    return data


def _get_gemini_api_key():
    import os
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        return ""


def extract_fields_with_llm(ocr_text, field_names, group_title):
    """
    Trích xuất danh sách trường dữ liệu từ văn bản OCR bằng Gemini API,
    tự sửa lỗi chính tả tiếng Việt rõ ràng và trả về dict theo đúng field_names.
    Nếu không có API key hoặc lỗi mạng/JSON thì trả về None để code rule-based xử lý dự phòng.
    """
    api_key = _get_gemini_api_key()
    if not api_key or not ocr_text.strip() or not field_names:
        return None

    try:
        import json
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        prompt = f"""
Bạn là trợ lý trích xuất dữ liệu hồ sơ tín dụng cá nhân tại Việt Nam.
Nhóm hồ sơ: {group_title}
Danh sách các trường cần trích xuất (giữ nguyên tên khóa chính xác):
{json.dumps(field_names, ensure_ascii=False)}

Quy tắc bắt buộc:
1. Chỉ trích xuất thông tin thực sự có cơ sở trong văn bản OCR bên dưới; nếu không có hoặc quá mờ không thể suy đoán chắc chắn thì đặt giá trị là null.
2. Tự sửa lỗi chính tả tiếng Việt, lỗi dấu và địa danh hành chính rõ ràng do OCR (ví dụ: "Đắk Lắc" -> "Đắk Lắk", "Phường Tuy Hoà" -> "Phường Tuy Hòa", "Sử dung chung cua vo va chong" -> "Sử dụng chung của vợ và chồng", lỗi mất dấu tiền tệ/số liệu).
3. Với các trường số tiền ("Doanh thu", "Chi phí", "Trả lãi ngân hàng", "Lợi nhuận", "Giá trị tài sản", "Vốn tự có", "Số tiền vay", "Vốn kinh doanh"), nếu nhận diện được số tiền nguyên đồng thì trả về số nguyên (integer), không kèm dấu chấm phẩy hay chữ "đồng".
4. Không bịa thông tin. Chỉ trả về một đối tượng JSON hợp lệ.

Văn bản OCR:
\"\"\"
{ocr_text[:8000]}
\"\"\"
""".strip()

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )

        raw_out = (response.text or "").strip()
        if not raw_out:
            return None

        parsed = json.loads(raw_out)
        if not isinstance(parsed, dict):
            return None

        result = {}
        money_fields = {
            "Doanh thu", "Chi phí", "Trả lãi ngân hàng",
            "Lợi nhuận", "Giá trị tài sản", "Vốn tự có",
            "Số tiền vay", "Vốn kinh doanh"
        }

        for f_name in field_names:
            val = parsed.get(f_name)
            if val is None or val == "":
                result[f_name] = None
            elif f_name in money_fields:
                if isinstance(val, int):
                    result[f_name] = val
                elif isinstance(val, float):
                    result[f_name] = int(val)
                else:
                    digits = re.sub(r"\D", "", str(val))
                    result[f_name] = int(digits) if digits.isdigit() else None
            else:
                result[f_name] = str(val).strip()

        return result
    except Exception:
        return None

# ==========================================
# 7. KIEM TRA TINH NHAT QUAN TAI CHINH
# ==========================================

def check_financial_data(data):

    revenue = data.get("Doanh thu")
    cost = data.get("Chi phí")
    interest = data.get("Trả lãi ngân hàng")
    profit = data.get("Lợi nhuận")

    if None in (revenue, cost, interest, profit):

        return (
            "Cần xác minh",
            "Thiếu hoặc chưa nhận diện được một "
            "trong các trường tài chính."
        )

    calculated_profit = revenue - cost - interest

    if calculated_profit == profit:

        return (
            "Khớp số liệu",
            f"Phép tính đúng: {revenue:,} - "
            f"{cost:,} - {interest:,} = {profit:,} đồng."
        )

    return (
        "Có chênh lệch",
        f"Lợi nhuận khai báo: {profit:,} đồng. "
        f"Lợi nhuận tính theo dữ liệu trích xuất: "
        f"{calculated_profit:,} đồng."
    )


# ==========================================
# CAU HINH 4 NHOM HO SO & CHECKLIST RIENG
# ==========================================

GROUPS_CONFIG = {
    "1. Hồ sơ pháp lý khách hàng": {
        "desc": "CCCD, giấy đăng ký kinh doanh và giấy tờ pháp lý khác.",
        "key_prefix": "grp1_legal",
        "checklist": {
            "CCCD": [
                "can cuoc cong dan",
                "can cuoc",
                "chung minh nhan dan",
                "so cccd",
                "ho va ten / full name",
                "idvnm"
            ],
            "Giấy chứng nhận đăng ký hộ kinh doanh": [
                "giay chung nhan dang ky ho kinh doanh",
                "ma so ho kinh doanh",
                "ten ho kinh doanh",
                "chu ho kinh doanh"
            ],
            "Giấy tờ pháp lý khác": [
                "giay xac nhan cu tru",
                "dang ky ket hon",
                "uy quyen",
                "phap ly"
            ]
        },
        "fields": [
            "Họ và tên",
            "Số CCCD",
            "Ngày sinh",
            "Giới tính",
            "Quốc tịch",
            "Quê quán",
            "Nơi thường trú",
            "Ngày cấp",
            "Cơ quan cấp",
            "Mã số hộ kinh doanh",
            "Tên hộ kinh doanh",
            "Chủ hộ kinh doanh",
            "Số CCCD chủ hộ",
            "Địa chỉ trụ sở",
            "Ngành nghề kinh doanh",
            "Mã ngành",
            "Vốn kinh doanh",
            "Ngày đăng ký"
        ]
    },
    "2. Hồ sơ tài sản bảo đảm": {
        "desc": "Giấy chứng nhận quyền sử dụng đất, giấy tờ sở hữu tài sản.",
        "key_prefix": "grp2_asset",
        "checklist": {
            "Giấy chứng nhận quyền sử dụng đất": [
                "giay chung nhan quyen su dung dat",
                "quyen so huu tai san gan lien voi dat",
                "thua dat so",
                "to ban do so",
                "so vao so cap giay chung nhan",
                "loai dat",
                "hinh thuc su dung",
                "thoi han su dung",
                "dia chi",
                "thay doi sau khi cap",
                "so do thua dat"
            ],
            "Giấy tờ sở hữu tài sản khác": [
                "giay dang ky xe",
                "dang kiem",
                "hoa don",
                "so huu tai san"
            ]
        },
        "fields": [
            "Người sử dụng đất",
            "Số CCCD của người sử dụng",
            "Số thửa đất",
            "Tờ bản đồ",
            "Diện tích",
            "Loại đất",
            "Thời hạn sử dụng",
            "Hình thức sử dụng",
            "Địa chỉ thửa đất",
            "Số phát hành giấy chứng nhận",
            "Số vào sổ cấp giấy chứng nhận",
            "Giá trị tài sản"
        ]
    },
    "3. Hồ sơ chứng minh tài chính": {
        "desc": "Doanh thu, chi phí, thu nhập, báo cáo tài chính và chứng từ liên quan.",
        "key_prefix": "grp3_finance",
        "checklist": {
            "Tài liệu thu nhập / doanh thu / chi phí": [
                "doanh thu",
                "thu nhap",
                "chi phi",
                "loi nhuan",
                "bang luong"
            ],
            "Báo cáo tài chính / chứng từ liên quan": [
                "bao cao tai chinh",
                "sao ke",
                "hoa don",
                "chung tu"
            ]
        },
        "fields": [
            "Doanh thu",
            "Chi phí",
            "Trả lãi ngân hàng",
            "Lợi nhuận",
            "Vốn tự có"
        ]
    },
    "4. Hồ sơ đề nghị cấp tín dụng": {
        "desc": "Giấy đề nghị vay vốn, phương án sử dụng vốn và các tài liệu liên quan.",
        "key_prefix": "grp4_credit",
        "checklist": {
            "Giấy đề nghị vay vốn": [
                "giay de nghi vay von",
                "don de nghi vay von",
                "de nghi vay von",
                "so tien vay von"
            ],
            "Phương án sử dụng vốn": [
                "phuong an vay von",
                "phuong an su dung von",
                "muc dich vay von",
                "ke hoach su dung von",
                "mua dat",
                "mua nha"
            ],
            "Tài liệu tín dụng liên quan": [
                "to trinh",
                "hop dong",
                "cam ket",
                "bao cao cic"
            ]
        },
        "fields": [
            "Họ tên",
            "CCCD",
            "Số tiền vay",
            "Thời hạn vay",
            "Phương án vay vốn",
            "Giá trị tài sản",
            "Vốn tự có"
        ]
    }
}


def detect_group_checklist(text, checklist_dict):
    norm = normalize_text(text)
    matched = []
    for item_name, keywords in checklist_dict.items():
        for kw in keywords:
            if normalize_text(kw) in norm:
                matched.append(item_name)
                break
    return matched if matched else ["Chưa nhận diện được"]


def extract_extra_credit_fields(text):
    lines = [
        re.sub(r"\s+", " ", ln).strip()
        for ln in text.splitlines()
        if ln.strip()
    ]
    full_text = "\n".join(lines)
    extra = {
        "Thời hạn vay": None,
        "Mục đích vay chi tiết": None,
    }
    term_line = find_line(lines, ["thoi han vay", "thoi gian vay"])
    if term_line:
        val = cut_between(term_line, [r"thoi\s*han\s*vay", r"thoi\s*gian\s*vay"], [r"\n"])
        extra["Thời hạn vay"] = val if val else term_line

    purpose_val = cut_between(
        full_text,
        [r"phuong\s*an\s*vay\s*von", r"muc\s*dich\s*vay"],
        [r"gia\s*tri", r"von\s*tu\s*co", r"so\s*tien\s*vay"]
    )
    if purpose_val:
        extra["Mục đích vay chi tiết"] = purpose_val
    return extra


def process_single_file(uploaded_file, group_cfg):
    from PIL import Image
    file_name = uploaded_file.name
    group_label = group_cfg.get("key_prefix", "ho_so")
    doc = fitz.open(stream=uploaded_file.getvalue(), filetype="pdf")
    page_count = len(doc)
    failed_count = 0
    file_text_parts = []
    page_records = []

    for idx, page in enumerate(doc):
        text, method = read_pdf_page(page)

        # Render ảnh trang để gửi Gemini Vision (ưu tiên cho tối đa 5 trang đầu để giữ tốc độ nhanh)
        page_img = None
        if idx < 5:
            try:
                from PIL import Image as _PILImage
                pix = page.get_pixmap(matrix=fitz.Matrix(160 / 72, 160 / 72), alpha=False)
                page_img = _PILImage.frombytes("RGB", [pix.width, pix.height], pix.samples)
            except Exception:
                page_img = None

        vision_fields = {}
        if page_img is not None:
            ai_res = extract_with_gemini_vision(
                page_img,
                doc_type_hint=file_name,
                ocr_fallback_text=text,
            )
            if ai_res and isinstance(ai_res.get("fields"), dict):
                vision_fields = {
                    k: v for k, v in ai_res["fields"].items()
                    if v is not None and v != ""
                }

        if text.strip() or vision_fields:
            if text.strip():
                file_text_parts.append(text)
            page_records.append({
                "page": idx + 1,
                "text": text,
                "method": f"{method} + Gemini Vision" if vision_fields else method,
                "vision_fields": vision_fields,
            })
        else:
            failed_count += 1

    doc.close()

    raw_full_text = "\n".join(file_text_parts)
    full_file_text = clean_ocr_spelling(raw_full_text)

    merged_data = extract_credit_data(full_file_text)
    merged_data.update({k: v for k, v in extract_cccd_data(full_file_text).items() if v is not None})
    merged_data.update({k: v for k, v in extract_land_certificate_data(full_file_text).items() if v is not None})
    merged_data.update({k: v for k, v in extract_business_reg_data(full_file_text).items() if v is not None})
    merged_data.update({k: v for k, v in extract_extra_credit_fields(full_file_text).items() if v is not None})

    llm_data = extract_fields_with_llm(full_file_text, group_cfg["fields"], group_label)
    if llm_data:
        for k, v in llm_data.items():
            if v is not None:
                merged_data[k] = v

    # Ưu tiên dữ liệu đọc trực tiếp từ ảnh qua Gemini Vision
    for p_rec in page_records:
        for k, v in (p_rec.get("vision_fields") or {}).items():
            if v is not None and v != "":
                merged_data[k] = v

    field_sources = {}
    for p_rec in page_records:
        p_clean_text = clean_ocr_spelling(p_rec["text"])
        p_data = extract_credit_data(p_clean_text)
        p_data.update({k: v for k, v in extract_cccd_data(p_clean_text).items() if v is not None})
        p_data.update({k: v for k, v in extract_land_certificate_data(p_clean_text).items() if v is not None})
        p_data.update({k: v for k, v in extract_business_reg_data(p_clean_text).items() if v is not None})
        p_data.update({k: v for k, v in extract_extra_credit_fields(p_clean_text).items() if v is not None})
        p_data.update({k: v for k, v in (p_rec.get("vision_fields") or {}).items() if v is not None})
        for f_name, f_val in p_data.items():
            if f_val is not None and f_name not in field_sources:
                field_sources[f_name] = p_rec["page"]

    checklist_source_text = full_file_text
    if not checklist_source_text.strip():
        vision_texts = []
        for p_rec in page_records:
            for v in (p_rec.get("vision_fields") or {}).values():
                if v is not None:
                    vision_texts.append(str(v))
        checklist_source_text = " ".join(vision_texts)

    matched_checklist = detect_group_checklist(checklist_source_text, group_cfg["checklist"])
    cccd_signals = [
        merged_data.get("Số CCCD"),
        merged_data.get("Ngày sinh"),
        merged_data.get("Giới tính"),
        merged_data.get("Ngày cấp"),
        merged_data.get("Cơ quan cấp"),
    ]
    if any(cccd_signals) and "CCCD" not in matched_checklist and "CCCD" in group_cfg.get("checklist", {}):
        if "Chưa nhận diện được" in matched_checklist:
            matched_checklist.remove("Chưa nhận diện được")
        matched_checklist.insert(0, "CCCD")

    land_signals = [
        merged_data.get("Người sử dụng đất"),
        merged_data.get("Số CCCD của người sử dụng"),
        merged_data.get("Số thửa đất"),
        merged_data.get("Tờ bản đồ"),
        merged_data.get("Diện tích"),
        merged_data.get("Loại đất"),
        merged_data.get("Thời hạn sử dụng"),
        merged_data.get("Hình thức sử dụng"),
        merged_data.get("Địa chỉ thửa đất"),
        merged_data.get("Số phát hành giấy chứng nhận"),
        merged_data.get("Số vào sổ cấp giấy chứng nhận"),
    ]
    if any(land_signals) and "Giấy chứng nhận quyền sử dụng đất" not in matched_checklist:
        if "Chưa nhận diện được" in matched_checklist:
            matched_checklist.remove("Chưa nhận diện được")
        matched_checklist.insert(0, "Giấy chứng nhận quyền sử dụng đất")

    return {
        "file_name": file_name,
        "page_count": page_count,
        "failed_count": failed_count,
        "page_records": page_records,
        "data": merged_data,
        "sources": field_sources,
        "matched_checklist": matched_checklist
    }


# ==========================================
# 8. GIAO DIEN NHAP HO SO
# ==========================================

st.header("1. Thông tin khách hàng")

col1, col2 = st.columns(2)

with col1:
    cif = st.text_input("Số CIF khách hàng")

with col2:
    customer_name = st.text_input("Tên khách hàng")

st.header("2. Tải hồ sơ theo 4 khu vực riêng")

uploaded_by_group = {}

for group_title, group_cfg in GROUPS_CONFIG.items():
    with st.expander(f"{group_title} — {group_cfg['desc']}", expanded=True):
        uploaded_by_group[group_title] = st.file_uploader(
            f"Tải PDF cho: {group_title}",
            type=["pdf"],
            accept_multiple_files=True,
            key=f"uploader_{group_cfg['key_prefix']}"
        )

if "review_result" not in st.session_state:
    st.session_state.review_result = None

if st.button("PHÂN TÍCH HỒ SƠ", type="primary"):

    has_any_file = any(bool(files) for files in uploaded_by_group.values())

    if not has_any_file:
        st.warning("Vui lòng tải lên ít nhất một file PDF ở một trong 4 khu vực.")
    else:
        all_group_results = {}
        all_documents_flat = []
        total_pages = 0
        failed_pages = 0

        with st.spinner("Đang đọc PDF, chạy OCR và phân tích 4 nhóm hồ sơ..."):
            for group_title, group_cfg in GROUPS_CONFIG.items():
                group_files = uploaded_by_group.get(group_title) or []
                group_docs = []

                for up_file in group_files:
                    try:
                        doc_item = process_single_file(up_file, group_cfg)
                        total_pages += doc_item["page_count"]
                        failed_pages += doc_item["failed_count"]
                        group_docs.append(doc_item)
                        all_documents_flat.append({
                            "group": group_title,
                            "file_name": doc_item["file_name"],
                            "data": doc_item["data"],
                            "sources": doc_item["sources"]
                        })
                    except Exception as err:
                        st.error(f"Lỗi xử lý {up_file.name}: {err}")

                all_group_results[group_title] = group_docs

        st.session_state.review_result = {
            "cif": cif,
            "customer_name": customer_name,
            "all_group_results": all_group_results,
            "all_documents_flat": all_documents_flat,
            "total_pages": total_pages,
            "failed_pages": failed_pages
        }

if st.session_state.review_result is not None:
    saved = st.session_state.review_result
    all_group_results = saved["all_group_results"]
    all_documents_flat = saved["all_documents_flat"]
    total_pages = saved["total_pages"]
    failed_pages = saved["failed_pages"]

    st.header("3. Kết quả đọc OCR, thông tin nhận diện và checklist từng khu vực")

    for group_title, group_cfg in GROUPS_CONFIG.items():
        group_docs = all_group_results.get(group_title) or []
        st.subheader(group_title)
        st.caption(group_cfg["desc"])

        if not group_docs:
            st.info("Chưa có tài liệu nào được xử lý ở khu vực này.")
            continue

        for doc_item in group_docs:
            with st.expander(f"Nội dung đọc & OCR: {doc_item['file_name']}"):
                for p_rec in doc_item["page_records"]:
                    st.text_area(
                        f"Trang {p_rec['page']} - {p_rec['method']}",
                        value=p_rec["text"],
                        height=160,
                        key=f"ocr_{group_cfg['key_prefix']}_{doc_item['file_name']}_{p_rec['page']}"
                    )
                if doc_item["failed_count"] > 0:
                    st.warning(f"Có {doc_item['failed_count']} trang không đọc được.")

            display_fields = group_cfg["fields"]
            with st.expander(f"Chỉnh sửa / bổ sung dữ liệu: {doc_item['file_name']}", expanded=False):
                for idx_f, f_name in enumerate(display_fields):
                    cur_val = "" if doc_item["data"].get(f_name) is None else str(doc_item["data"].get(f_name))
                    edited_val = st.text_input(
                        f_name,
                        value=cur_val,
                        key=f"edit_{group_cfg['key_prefix']}_{doc_item['file_name']}_{idx_f}"
                    ).strip()

                    if edited_val:
                        if f_name in [
                            "Doanh thu", "Chi phí", "Trả lãi ngân hàng",
                            "Lợi nhuận", "Giá trị tài sản", "Vốn tự có",
                            "Số tiền vay", "Vốn kinh doanh"
                        ]:
                            digits_only = re.sub(r"\D", "", edited_val)
                            if digits_only.isdigit():
                                doc_item["data"][f_name] = int(digits_only)
                        else:
                            doc_item["data"][f_name] = edited_val
                    else:
                        doc_item["data"][f_name] = None

            table_rows = []
            for f_name in display_fields:
                val = doc_item["data"].get(f_name)
                if val is None:
                    disp_val = "Chưa nhận diện được"
                    status_str = "Cần xác minh"
                elif isinstance(val, int):
                    disp_val = f"{val:,} đồng"
                    status_str = "Đã trích xuất"
                else:
                    disp_val = str(val)
                    status_str = "Đã trích xuất"

                table_rows.append({
                    "Trường dữ liệu": f_name,
                    "Giá trị nhận diện": disp_val,
                    "Trạng thái": status_str
                })

            st.dataframe(
                pd.DataFrame(table_rows),
                use_container_width=True,
                hide_index=True
            )

            if group_title == "3. Hồ sơ chứng minh tài chính":
                fin_status, fin_exp = check_financial_data(doc_item["data"])
                if fin_status == "Khớp số liệu":
                    st.success(f"Kiểm tra tài chính: {fin_status} — {fin_exp}")
                elif fin_status == "Có chênh lệch":
                    st.warning(f"Kiểm tra tài chính: {fin_status} — {fin_exp}")
                else:
                    st.info(f"Kiểm tra tài chính: {fin_status} — {fin_exp}")

        st.markdown(f"**Checklist riêng — {group_title}**")
        grp_checklist_rows = []
        for item_name in group_cfg["checklist"].keys():
            matched_files = [
                d["file_name"]
                for d in group_docs
                if item_name in d.get("matched_checklist", [])
            ]
            if matched_files:
                grp_checklist_rows.append({
                    "Hạng mục checklist": item_name,
                    "Tài liệu khớp": " | ".join(matched_files),
                    "Trạng thái": "Đã có"
                })
            else:
                grp_checklist_rows.append({
                    "Hạng mục checklist": item_name,
                    "Tài liệu khớp": "Chưa tìm thấy",
                    "Trạng thái": "Chưa nhận diện được"
                })

        st.dataframe(
            pd.DataFrame(grp_checklist_rows),
            use_container_width=True,
            hide_index=True
        )

    if all_documents_flat:
        st.markdown("---")
        st.header("4. Tổng hợp và đối chiếu thông tin giữa 4 khu vực")

        cross_checks = [
            ("Họ tên / Người sử dụng", ["Họ tên", "Họ và tên", "Người sử dụng đất", "Chủ hộ kinh doanh"]),
            ("Số CCCD", ["CCCD", "Số CCCD", "Số CCCD của người sử dụng", "Số CCCD chủ hộ"]),
            ("Giá trị tài sản", ["Giá trị tài sản"]),
            ("Vốn tự có", ["Vốn tự có"]),
            ("Số tiền vay", ["Số tiền vay"])
        ]

        mismatch_records = []
        comparable_count = 0

        for label_name, candidate_keys in cross_checks:
            found_entries = []
            for doc_entry in all_documents_flat:
                for k in candidate_keys:
                    val = doc_entry["data"].get(k)
                    if val is not None:
                        src_page = doc_entry["sources"].get(k, "Không xác định")
                        found_entries.append({
                            "Nhóm": doc_entry["group"],
                            "Tài liệu": doc_entry["file_name"],
                            "Trang": src_page,
                            "Giá trị": val
                        })
                        break

            if len(found_entries) >= 2:
                comparable_count += 1
                unique_vals = set(str(x["Giá trị"]) for x in found_entries)
                if len(unique_vals) > 1:
                    detail_parts = []
                    for x in found_entries:
                        v_disp = f"{x['Giá trị']:,} đồng" if isinstance(x["Giá trị"], int) else str(x["Giá trị"])
                        detail_parts.append(f"[{x['Nhóm']}] {x['Tài liệu']} (Trang {x['Trang']}): {v_disp}")

                    priority = "Cao" if label_name in ["Họ tên / Người sử dụng", "Số CCCD", "Số tiền vay", "Giá trị tài sản"] else "Trung bình"
                    mismatch_records.append({
                        "Trường đối chiếu": label_name,
                        "Chi tiết giữa các tài liệu": " | ".join(detail_parts),
                        "Mức độ ưu tiên": priority,
                        "Trạng thái": "Cần xác minh"
                    })

        if mismatch_records:
            st.warning("Phát hiện thông tin khác nhau giữa các tài liệu. Cần cán bộ kiểm tra và xác minh.")
            st.dataframe(
                pd.DataFrame(mismatch_records),
                use_container_width=True,
                hide_index=True
            )
        else:
            if comparable_count == 0:
                st.info("Chưa có đủ dữ liệu từ ít nhất hai tài liệu để thực hiện đối chiếu.")
            else:
                st.success("Chưa phát hiện khác biệt ở các trường đã có đủ dữ liệu để đối chiếu.")

        st.markdown("---")
        st.header("5. Thống kê xử lý hồ sơ")

        extracted_count = sum(
            v is not None
            for d in all_documents_flat
            for v in d["data"].values()
        )
        total_fields = sum(
            len(d["data"])
            for d in all_documents_flat
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Số tài liệu", len(all_documents_flat))
        m2.metric("Tổng số trang", total_pages)
        m3.metric("Trường đã nhận diện", f"{extracted_count}/{total_fields}")
        m4.metric("Trang chưa đọc được", failed_pages)

    # ==================================
    # 6. PHAT HIEN DIEM BAT THUONG & RAO SOAT LAI
    # ==================================
    st.markdown("---")
    st.header("6. Tổng hợp điểm bất thường và rà soát lại")

    anomalies = []

    for doc_entry in all_documents_flat:
        f_status, f_msg = check_financial_data(doc_entry["data"])
        if f_status == "Có chênh lệch":
            anomalies.append({
                "Loại bất thường": "Lệch số liệu tài chính",
                "Tài liệu & Vị trí": f"[{doc_entry['group']}] {doc_entry['file_name']}",
                "Nội dung liên quan": f_msg,
                "Mức độ": "Cao"
            })

    for doc_entry in all_documents_flat:
        d = doc_entry["data"]
        ts = d.get("Giá trị tài sản")
        vtc = d.get("Vốn tự có")
        vay = d.get("Số tiền vay")
        if isinstance(ts, int) and isinstance(vay, int):
            vtc_val = vtc if isinstance(vtc, int) else 0
            if vtc_val + vay != ts:
                anomalies.append({
                    "Loại bất thường": "Cơ cấu nguồn vốn chưa khớp giá trị tài sản",
                    "Tài liệu & Vị trí": f"[{doc_entry['group']}] {doc_entry['file_name']}",
                    "Nội dung liên quan": f"Vốn tự có ({vtc_val:,} đ) + Số tiền vay ({vay:,} đ) = {vtc_val + vay:,} đ, khác Giá trị tài sản ({ts:,} đ).",
                    "Mức độ": "Trung bình"
                })

    if anomalies:
        st.warning(f"Phát hiện {len(anomalies)} điểm bất thường cần rà soát kỹ:")
        st.dataframe(
            pd.DataFrame(anomalies),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("Chưa phát hiện thêm điểm bất thường ngoài các cảnh báo đối chiếu ở mục 4.")

    # ==================================
    # 7. XUAT BAO CAO RA SOAT & LAM MOI PHIEN
    # ==================================
    st.markdown("---")
    st.header("7. Xuất báo cáo rà soát và rà soát lại")

    if "all_documents_flat" not in locals():
        all_documents_flat = []
    if "total_pages" not in locals():
        total_pages = 0
    if "extracted_count" not in locals():
        extracted_count = 0
    if "total_fields" not in locals():
        total_fields = 0

    report_lines = [
        "BÁO CÁO RÀ SOÁT HỒ SƠ TÍN DỤNG KHCN (AI CREDIT FILE REVIEWER)",
        f"Số CIF: {cif or 'Chưa nhập'} | Tên khách hàng: {customer_name or 'Chưa nhập'}",
        f"Số tài liệu: {len(all_documents_flat)} | Tổng số trang: {total_pages} | Trường đã nhận diện: {extracted_count}/{total_fields}",
        "-" * 60,
        "I. ĐIỂM BẤT THƯỜNG CẦN XEM XÉT:",
    ]

    if anomalies:
        for idx_a, a_item in enumerate(anomalies, 1):
            report_lines.append(
                f"{idx_a}. [{a_item['Mức độ']}] {a_item['Loại bất thường']} - {a_item['Tài liệu & Vị trí']}: {a_item['Nội dung liên quan']}"
            )
    else:
        report_lines.append("- Không có cảnh báo bất thường bổ sung.")

    report_lines.append("-" * 60)
    report_lines.append("II. CHI TIẾT CÁC TÀI LIỆU ĐÃ RÀ SOÁT:")
    for doc_entry in all_documents_flat:
        report_lines.append(f"* [{doc_entry['group']}] {doc_entry['file_name']}")
        for k, v in doc_entry["data"].items():
            if v is not None:
                v_str = f"{v:,} đồng" if isinstance(v, int) else str(v)
                pg = doc_entry["sources"].get(k, "N/A")
                report_lines.append(f"   - {k} (Trang {pg}): {v_str}")

    report_text = "\n".join(report_lines)

    col_dl, col_reset = st.columns(2)
    with col_dl:
        st.download_button(
            label="Tải báo cáo rà soát (.txt)",
            data=report_text.encode("utf-8"),
            file_name="bao_cao_ra_soat_ho_so_tin_dung.txt",
            mime="text/plain",
            use_container_width=True
        )
    with col_reset:
        if st.button("Xóa kết quả để rà soát hồ sơ mới", use_container_width=True):
            st.session_state.review_result = None
            st.rerun()

st.markdown("---")