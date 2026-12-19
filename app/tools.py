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
    ["web", "ويب", "مواقع", "frontend", "backend", "full stack", "fullstack", "html", "css", "javascript", "react", "node", "php", "laravel"],
    ["data", "بيانات", "تحليل بيانات", "data analysis", "data science", "علوم البيانات", "power bi", "باور بي اي"],
    ["ai", "ذكاء اصطناعي", "artificial intelligence", "machine learning", "تعلم الاله", "deep learning"],
    ["excel", "اكسل", "اكسيل", "اوفيس", "office", "icdl", "mos", "word", "وورد"],
    ["sql", "database", "قواعد بيانات", "oracle", "اوراكل", "erp"],
    ["kids", "اطفال", "للاطفال", "طفل", "ابني", "بنتي", "صغير"],
    ["robotics", "روبوت", "روبوتات", "arduino", "اردوينو"],
    ["management", "اداره", "استراتيجيه", "pmp", "اداره مشروعات", "hr", "موارد بشريه"],
    ["marketing", "تسويق", "ديجيتال ماركتنج", "digital marketing"],
    ["hardware", "صيانه", "هاردوير", "اجهزه"],
    ["programming", "برمجه", "تطوير", "برمجيات", "software", "developer", "كود"],
    ["online", "اونلاين", "ون لاين", "اون لاين", "عن بعد", "حضور", "حضوري"],
    ["شهاده", "شهادات", "معتمده", "معتمد", "اعتماد", "certificate", "certificates"],
    ["محاضرات", "محاضره", "اسبوعيه", "اسبوع", "جدول", "مواعيد", "ايام", "schedule", "sessions", "lectures"],
    ["لابتوب", "لاب توب", "كمبيوتر", "كومبيوتر", "جهاز", "اجهزه", "laptop", "pc"],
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


# ---------------------------------------------------------------------------
# Load static JSON datasets once into memory
# ---------------------------------------------------------------------------
def _load_json(path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


COURSES: List[Dict[str, Any]] = _load_json(COURSES_FILE)
INSTITUTE_INFO: Dict[str, Any] = _load_json(INSTITUTE_INFO_FILE)
FAQS: List[Dict[str, Any]] = _load_json(FAQS_FILE)


def _is_kids_course(course: Dict[str, Any]) -> bool:
    text = normalize_text(
        f"{course.get('domain', '')} {course.get('title', '')} {' '.join(course.get('target_audience', []))}"
    )
    return "للاطفال" in text or "اطفال" in text


def _format_pricing(pricing: Dict[str, Any], pricing_tier: Optional[str] = None) -> Dict[str, Any]:
    if not pricing:
        return {}
    if pricing_tier and pricing_tier in pricing:
        return {TIER_LABELS[pricing_tier]: pricing[pricing_tier], "currency": "EGP"}

    values = [v for v in pricing.values() if v is not None]
    if values and len(set(values)) == 1:
        return {
            "سعر موحد لجميع الفئات (مدنيون، ضباط شرطة، أسر ضباط، ضباط جيش - بدون خصم إضافي)": values[0],
            "currency": "EGP",
        }

    formatted = {
        TIER_LABELS.get(k, k): v
        for k, v in pricing.items()
        if v is not None
    }
    formatted["currency"] = "EGP"
    return formatted


def _format_compact_course(course: Dict[str, Any], pricing_tier: Optional[str] = None) -> Dict[str, Any]:
    return {
        "course_id": course.get("course_id"),
        "title": course.get("title"),
        "domain": course.get("domain"),
        "difficulty": course.get("difficulty"),
        "duration_hours": course.get("duration_hours"),
        "pricing_egp": _format_pricing(course.get("pricing", {}), pricing_tier),
    }


# ---------------------------------------------------------------------------
# Tool 1: list_domains
# ---------------------------------------------------------------------------
def list_domains(for_kids: Optional[bool] = None) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for c in COURSES:
        is_kids = _is_kids_course(c)
        if for_kids is True and not is_kids:
            continue
        if for_kids is False and is_kids:
            continue
        domain = c.get("domain", "أخرى")
        counts[domain] = counts.get(domain, 0) + 1

    domains_list = [
        {"domain": dom, "course_count": cnt}
        for dom, cnt in sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    ]
    return {
        "total_domains": len(domains_list),
        "total_courses": sum(counts.values()),
        "domains": domains_list,
    }


# ---------------------------------------------------------------------------
# Tool 2: search_courses (compact cards, hard cap = 5)
# ---------------------------------------------------------------------------
def search_courses(
    query: Optional[str] = None,
    domain: Optional[str] = None,
    difficulty: Optional[str] = None,
    max_price: Optional[int] = None,
    pricing_tier: Optional[str] = None,
    for_kids: Optional[bool] = None,
    limit: int = 5,
) -> Dict[str, Any]:
    limit = max(1, min(int(limit or 5), 5))
    tier_key = pricing_tier if pricing_tier in TIER_LABELS else "civilian"

    norm_domain = normalize_text(domain) if domain else ""
    norm_diff = normalize_text(difficulty) if difficulty else ""
    query_terms = expand_query_terms(query) if query else []

    scored: List[tuple] = []
    for c in COURSES:
        if for_kids is True and not _is_kids_course(c):
            continue
        if for_kids is False and _is_kids_course(c):
            continue

        if norm_domain:
            if norm_domain not in normalize_text(c.get("domain", "")):
                continue

        if norm_diff:
            if norm_diff not in normalize_text(c.get("difficulty", "")):
                continue

        price_val = c.get("pricing", {}).get(tier_key)
        if max_price is not None and price_val is not None:
            if price_val > max_price:
                continue

        score = 0
        if query_terms:
            title_norm = normalize_text(c.get("title", ""))
            domain_norm = normalize_text(c.get("domain", ""))
            skills_norm = normalize_text(" ".join(c.get("skills_taught", [])))
            audience_norm = normalize_text(" ".join(c.get("target_audience", [])))
            cid_norm = normalize_text(c.get("course_id", ""))

            for term in query_terms:
                if term == cid_norm:
                    score += 10
                if term in title_norm:
                    score += 5
                if term in domain_norm:
                    score += 3
                if term in skills_norm:
                    score += 2
                if term in audience_norm:
                    score += 2

            if score == 0:
                continue
        else:
            score = 1

        scored.append((score, price_val or 0, c))

    # Sort by highest relevance score, then lowest price
    scored.sort(key=lambda item: (-item[0], item[1]))
    top_matches = [_format_compact_course(item[2], pricing_tier) for item in scored[:limit]]

    if not top_matches:
        return {
            "found": 0,
            "message": "لا توجد دورات مطابقة لهذا البحث في قائمة المعهد الحالية.",
            "available_domains": [d["domain"] for d in list_domains()["domains"]],
        }

    return {
        "found": len(scored),
        "showing": len(top_matches),
        "courses": top_matches,
    }


# ---------------------------------------------------------------------------
# Tool 3: get_course_details (max 3 courses, strips internal notes)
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

        # 2) Fallback: match by course title if the LLM passed a title instead of ID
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
# Tool 4: get_institute_info (unified institute_info.json + faqs.json)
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
        # Default lightweight overview if called with no arguments
        response["location_and_contact"] = _clean_empty(INSTITUTE_INFO.get("location_and_contact", {}))
        response["working_hours"] = _clean_empty(INSTITUTE_INFO.get("working_hours", {}))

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
# OpenAI-compatible tool schemas (lean descriptions to save context tokens)
# ---------------------------------------------------------------------------
TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_domains",
            "description": "عرض قائمة المجالات المتاحة في المعهد وعدد الدورات في كل مجال. استخدمها عند الأسئلة العامة مثل: عندكم كورسات إيه؟",
            "parameters": {
                "type": "object",
                "properties": {
                    "for_kids": {
                        "type": "boolean",
                        "description": "اختياري: true لمجالات الأطفال فقط، false للكبار فقط.",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_courses",
            "description": "البحث في دورات المعهد وتصفيتها حسب الكلمة المفتاحية أو المجال أو المستوى أو السعر أو للأطفال. تُرجع ملخصاً وأسعاراً لأقرب 5 دورات.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "كلمة بحث بالعربي أو الإنجليزي (مثل Python أو CCNA أو جرافيك أو تحليل بيانات).",
                    },
                    "domain": {
                        "type": "string",
                        "description": "اسم المجال للتصفية (اختياري).",
                    },
                    "difficulty": {
                        "type": "string",
                        "enum": ["مبتدئ", "متوسط", "متقدم"],
                        "description": "مستوى الدورة (اختياري).",
                    },
                    "max_price": {
                        "type": "integer",
                        "description": "الحد الأقصى للسعر بالجنيه المصري (اختياري).",
                    },
                    "pricing_tier": {
                        "type": "string",
                        "enum": ["civilian", "police_officers", "army_families", "army_officers"],
                        "description": "فئة التسعير المطلوبة (اختياري).",
                    },
                    "for_kids": {
                        "type": "boolean",
                        "description": "true لدورات الأطفال فقط، false لدورات الكبار فقط (اختياري).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_course_details",
            "description": "جلب التفاصيل الكاملة لدورة إلى 3 دورات (المحتوى والوحدات، المهارات، الفئة المستهدفة، المتطلبات المسبقة، والأسعار). استخدمها عند السؤال عن المنهج أو الملاءمة أو المقارنة.",
            "parameters": {
                "type": "object",
                "properties": {
                    "course_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "قائمة من 1 إلى 3 معرفات دورات (course_id) أو أسماء الدورات.",
                    },
                    "include_modules": {
                        "type": "boolean",
                        "description": "true لإرجاع تفاصيل الوحدات الدراسية، false للمتطلبات والمهارات فقط.",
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
            "description": "جلب معلومات المعهد (العنوان، التليفون، الواتساب، مواعيد العمل، خطوات وأوراق الحجز، القواعد) والبحث في الأسئلة الشائعة (الشهادات، المواعيد، الأونلاين، الدفع، الأطفال).",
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
                        "description": "كلمة بحث في الأسئلة الشائعة مثل: شهادة، أونلاين، حجز، دفع، أطفال، لابتوب، مواعيد (اختياري).",
                    },
                },
            },
        },
    },
]

_TOOL_DISPATCH = {
    "list_domains": list_domains,
    "search_courses": search_courses,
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
