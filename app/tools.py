import json
import re
from typing import Any, Dict, List, Optional

from app.config import COURSES_FILE, FAQS_FILE, INSTITUTE_INFO_FILE

# ---------------------------------------------------------------------------
# Text normalization & bilingual (Egyptian Arabic <-> English) synonyms
# ---------------------------------------------------------------------------
_ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670]")
_PUNCTUATION = re.compile(r"[^\w\s\u0600-\u06FF]+")

SYNONYM_GROUPS: List[List[str]] = [
    ["python", "بايثون", "بيثون"],
    ["ccna", "سيسكو", "cisco", "شبكات", "network", "networking"],
    ["ccnp", "سيسكو متقدم"],
    ["cyber", "cybersecurity", "security", "امن سيبراني", "الامن السيبراني", "حمايه"],
    ["linux", "لينكس", "ريد هات", "red hat", "redhat"],
    ["photoshop", "فوتوشوب", "جرافيك", "graphic", "تصميم جرافيك"],
    ["illustrator", "اليستريتور", "الستريتور", "indesign", "انديزاين"],
    ["3d max", "3ds max", "ثري دي ماكس", "ماكس", "نمذجه"],
    ["v-ray", "vray", "في راي", "رندر"],
    ["revit", "ريفيت", "bim", "معماري", "عماره"],
    ["autocad", "اوتوكاد", "cad", "رسم هندسي"],
    ["after effects", "افتر افكتس", "افتر افكت", "موشن", "motion", "motion graphics"],
    ["premiere", "بريمير", "مونتاج", "فيديو", "video"],
    ["flutter", "فلاتر", "موبايل", "mobile", "تطبيقات"],
    ["web", "ويب", "مواقع", "frontend", "backend", "full stack", "fullstack"],
    ["data", "بيانات", "تحليل بيانات", "data analysis", "data science", "علوم البيانات"],
    ["ai", "ذكاء اصطناعي", "artificial intelligence", "machine learning"],
    ["excel", "اكسل", "اكسيل", "اوفيس", "office", "icdl", "mos", "word", "وورد"],
    ["sql", "database", "قواعد بيانات", "oracle", "اوراكل", "erp"],
    ["kids", "اطفال", "للاطفال", "طفل", "ابني", "بنتي"],
    ["robotics", "روبوت", "روبوتات", "arduino", "اردوينو"],
    ["management", "اداره", "استراتيجيه", "pmp", "اداره مشروعات", "hr", "موارد بشريه", "بيزنس", "اعمال", "business"],
    ["marketing", "تسويق", "ديجيتال ماركتنج", "digital marketing"],
    ["hardware", "صيانه", "هاردوير", "اجهزه"],
    ["online", "اونلاين", "ون لاين", "اون لاين", "عن بعد", "حضور", "حضوري"],
    ["شهاده", "شهادات", "معتمده", "معتمد", "اعتماد", "certificate", "certificates"],
    ["محاضرات", "محاضره", "اسبوعيه", "اسبوع", "جدول", "مواعيد", "ايام", "schedule", "sessions", "lectures"],
    ["لابتوب", "لاب توب", "كمبيوتر", "كومبيوتر", "جهاز", "اجهزه", "laptop", "pc"],
    ["حجز", "تسجيل", "اوراق", "مستندات", "بطاقه", "كارنيه", "register", "registration", "documents"],
]

TIER_LABELS = {
    "civilian": "مدنيون",
    "police_officers": "ضباط شرطة",
    "army_families": "أسر ضباط القوات المسلحة",
    "army_officers": "ضباط القوات المسلحة",
}


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.lower().strip()
    text = _ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    text = _PUNCTUATION.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def expand_query_terms(query: str) -> List[str]:
    norm_q = normalize_text(query)
    if not norm_q:
        return []
    terms = set(norm_q.split())
    terms.add(norm_q)

    for group in SYNONYM_GROUPS:
        norm_group = [normalize_text(item) for item in group]
        if any(g in norm_q or any(t == g for t in terms) for g in norm_group):
            terms.update(norm_group)
    return [t for t in terms if len(t) >= 2]


def _clean_empty(obj: Any) -> Any:
    """Recursively remove empty strings, empty lists, and internal-only fields."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if k == "data_quality_note":
                continue
            cv = _clean_empty(v)
            if cv not in ("", [], {}, None):
                cleaned[k] = cv
        return cleaned
    if isinstance(obj, list):
        cleaned_list = [_clean_empty(item) for item in obj]
        return [item for item in cleaned_list if item not in ("", [], {}, None)]
    return obj


def _format_pricing(pricing: Dict[str, Any]) -> Dict[str, Any]:
    if not pricing:
        return {}
    values = [v for v in pricing.values() if v is not None]
    if values and len(set(values)) == 1:
        return {
            "سعر موحد لجميع الفئات (مدنيون، ضباط شرطة، أسر ضباط، ضباط جيش - بدون خصم إضافي)": values[0],
            "currency": "EGP",
        }
    formatted = {TIER_LABELS.get(k, k): v for k, v in pricing.items() if v is not None}
    formatted["currency"] = "EGP"
    return formatted


# ---------------------------------------------------------------------------
# Load static JSON datasets once into memory
# ---------------------------------------------------------------------------
def _load_json(path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


COURSES: List[Dict[str, Any]] = _load_json(COURSES_FILE)
INSTITUTE_INFO: Dict[str, Any] = _load_json(INSTITUTE_INFO_FILE)
FAQS: List[Dict[str, Any]] = _load_json(FAQS_FILE)


# ---------------------------------------------------------------------------
# Tool 1: get_course_details (max 3 courses, strips internal notes)
# ---------------------------------------------------------------------------
def get_course_details(
    course_ids: List[str],
    include_modules: bool = True,
) -> Dict[str, Any]:
    if isinstance(course_ids, str):
        course_ids = [course_ids]
    requested = (course_ids or [])[:3]

    results = []
    not_found = []

    for ref in requested:
        ref_norm = normalize_text(ref)
        match = None

        # 1) Exact course_id match
        for c in COURSES:
            if normalize_text(c.get("course_id", "")) == ref_norm:
                match = c
                break

        # 2) Fallback: match by course title
        if match is None:
            terms = expand_query_terms(ref)
            best_score = 0
            for c in COURSES:
                title_norm = normalize_text(c.get("title", ""))
                score = sum(2 for t in terms if t in title_norm)
                if score > best_score:
                    best_score = score
                    match = c

        if match:
            cleaned = _clean_empty(match)
            if "pricing" in cleaned:
                cleaned["pricing_egp"] = _format_pricing(cleaned.pop("pricing"))
            if not include_modules:
                cleaned.pop("modules", None)
            results.append(cleaned)
        else:
            not_found.append(ref)

    return {
        "found": len(results),
        "courses": results,
        "not_found": not_found if not_found else None,
    }


# ---------------------------------------------------------------------------
# Tool 2: get_institute_info (booking docs, policies, and scalable FAQs)
# ---------------------------------------------------------------------------
def get_institute_info(
    section: Optional[str] = None,
    faq_query: Optional[str] = None,
) -> Dict[str, Any]:
    response: Dict[str, Any] = {}

    valid_sections = list(INSTITUTE_INFO.keys())
    if section and section in INSTITUTE_INFO:
        response[section] = _clean_empty(INSTITUTE_INFO[section])
    elif not faq_query:
        response["registration_and_booking"] = _clean_empty(
            INSTITUTE_INFO.get("registration_and_booking", {})
        )

    if faq_query:
        terms = expand_query_terms(faq_query)
        scored_faqs = []
        for faq in FAQS:
            haystack = normalize_text(
                f"{faq.get('topic', '')} {faq.get('question', '')} {faq.get('answer', '')}"
            )
            score = sum(1 for t in terms if t in haystack)
            if score > 0:
                scored_faqs.append((score, faq))

        scored_faqs.sort(key=lambda x: -x[0])
        response["matching_faqs"] = [
            {"question": f["question"], "answer": f["answer"]}
            for _, f in scored_faqs[:3]
        ]

    if not response:
        response["available_sections"] = valid_sections

    return response


# ---------------------------------------------------------------------------
# OpenAI/Ollama tool schemas (2 lean, focused tools)
# ---------------------------------------------------------------------------
TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_course_details",
            "description": "جلب التفاصيل الكاملة لدورة إلى 3 دورات (الوحدات الدراسية والمنهج، المهارات، الفئة المستهدفة، المتطلبات المسبقة). استخدمها عند السؤال عن محتوى دورة أو المقارنة التفصيلية بين دورتين.",
            "parameters": {
                "type": "object",
                "properties": {
                    "course_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "قائمة من 1 إلى 3 أسماء دورات (أو معرفاتها) كما وردت في الكتالوج.",
                    },
                    "include_modules": {
                        "type": "boolean",
                        "description": "true لإرجاع تفاصيل الوحدات الدراسية، false للمهارات والفئة المستهدفة فقط.",
                    },
                },
                "required": ["course_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_institute_info",
            "description": "جلب خطوات الحجز والأوراق المطلوبة وقواعد المعهد والبحث في الأسئلة الشائعة.",
            "parameters": {
                "type": "object",
                "properties": {
                    "section": {
                        "type": "string",
                        "enum": [
                            "institute_profile",
                            "location_and_contact",
                            "working_hours",
                            "registration_and_booking",
                            "policies_and_rules",
                        ],
                        "description": "القسم المطلوب من بيانات المعهد (اختياري).",
                    },
                    "faq_query": {
                        "type": "string",
                        "description": "كلمة بحث في الأسئلة الشائعة (اختياري).",
                    },
                },
            },
        },
    },
]

_TOOL_DISPATCH = {
    "get_course_details": get_course_details,
    "get_institute_info": get_institute_info,
}


def execute_tool(name: str, arguments: Dict[str, Any]) -> str:
    fn = _TOOL_DISPATCH.get(name)
    if fn is None:
        result: Dict[str, Any] = {"error": f"Unknown tool: {name}"}
    else:
        try:
            result = fn(**(arguments or {}))
        except Exception as exc:
            result = {"error": f"Tool execution error: {exc}"}
    return json.dumps(_clean_empty(result), ensure_ascii=False)
