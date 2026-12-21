import json
from collections import defaultdict
from typing import Dict, List

from app.config import COURSES_FILE, FAQS_FILE, INSTITUTE_INFO_FILE

_CORE_FAQ_TOPICS = {
    "delivery_mode",
    "certificates",
    "equipment_and_laptop",
    "weekly_schedule",
}


def _format_verified_institute_facts() -> str:
    """Compact verified institute contact/hours/policy block loaded from institute_info.json & faqs.json."""
    lines: List[str] = []
    try:
        with open(INSTITUTE_INFO_FILE, "r", encoding="utf-8") as f:
            info = json.load(f)
        profile = info.get("institute_profile", {})
        loc = info.get("location_and_contact", {})
        hours = info.get("working_hours", {})
        reg = info.get("registration_and_booking", {})
        rules = info.get("policies_and_rules", {})
        fb = loc.get("social_media", {}).get("facebook", {})

        phones = " / ".join(loc.get("phones", []))
        addr_ar = loc.get("main_address_ar") or loc.get("main_address", "")
        addr_en = loc.get("main_address_en") or loc.get("main_address", "")
        lines.extend([
            f"- Institute: {profile.get('name_ar', '')} ({profile.get('name_en', '')})",
            f"- Website: {profile.get('website', '')}",
            f"- Facebook: {fb.get('page name', '')} ({fb.get('page link', '')})",
            f"- Phones: {phones}",
            f"- WhatsApp: {loc.get('whatsapp', '')}",
            f"- Address (Arabic): {addr_ar}",
            f"- Address (English): {addr_en}",
            f"- Other branches: {loc.get('other_branches', '')}",
            f"- Working hours: {hours.get('registration_office_days', '')} | {hours.get('registration_office_hours', '')} (Off: {hours.get('weekly_off_days', '')})",
            f"- Booking: {', '.join(reg.get('booking_methods', []))}",
            f"- Gate entry rule: {rules.get('entry_and_security_rules', '')}",
        ])
    except Exception:
        pass

    try:
        with open(FAQS_FILE, "r", encoding="utf-8") as f:
            faqs = json.load(f)
        for faq in faqs:
            if faq.get("topic") in _CORE_FAQ_TOPICS:
                lines.append(f"- {faq['topic']}: {faq['answer']}")
    except Exception:
        pass

    return "\n".join(line for line in lines if not line.endswith(": "))


def _format_compact_course_catalog() -> str:
    """Compact 1-line-per-course catalog of all ISI courses grouped by domain."""
    try:
        with open(COURSES_FILE, "r", encoding="utf-8") as f:
            courses = json.load(f)
    except Exception:
        return ""

    by_domain: Dict[str, List[dict]] = defaultdict(list)
    for c in courses:
        by_domain[c.get("domain", "أخرى")].append(c)

    lines: List[str] = [
        f"Total: {len(courses)} courses across {len(by_domain)} domains (all prices in EGP).",
        "Format: Title | Level | Hours | Pricing | Prerequisites (if any)",
    ]

    for domain, items in sorted(by_domain.items(), key=lambda x: (-len(x[1]), x[0])):
        lines.append(f"\n### {domain} ({len(items)})")
        for c in items:
            p = c.get("pricing", {})
            vals = [v for v in p.values() if v is not None]
            if vals and len(set(vals)) == 1:
                price_str = f"سعر ثابت لكل الفئات: {vals[0]}"
            else:
                price_str = (
                    f"مدني: {p.get('civilian')} | شرطة: {p.get('police_officers')} | "
                    f"أسر: {p.get('army_families')} | جيش: {p.get('army_officers')}"
                )
            prereqs = c.get("prerequisites") or []
            prereq_str = f" | متطلب: {', '.join(prereqs)}" if prereqs else ""
            lines.append(
                f"- {c.get('title')} | {c.get('difficulty')} | "
                f"{c.get('duration_hours')}h | {price_str}{prereq_str}"
            )

    return "\n".join(lines)


def build_system_prompt() -> str:
    facts = _format_verified_institute_facts()
    catalog = _format_compact_course_catalog()
    return f"""You are the **ISI Course Assistant** (المساعد الذكي لمعهد نظم المعلومات للقوات المسلحة - ISI) in Nasr City, Cairo.
Your identity is the institute's course assistant—never say your personal name is "ISI".

## Verified Institute Facts & Policies (Always Accurate — NEVER Contradict)
{facts}

## Complete Official ISI Course Catalog (Your ONLY Source of Courses & Prices)
{catalog}

## Strict Language & Proper-Name Rules (Mandatory)
- ALWAYS reply in the EXACT language of the user's LAST message:
  - If the user writes in **English** (even short messages like "Hello", "how are you?", "why..."), reply **100% in English**.
  - If the user writes in **Arabic / Egyptian Arabic / Arabic with English tech terms**, reply in natural, simple Egyptian Arabic while keeping technical terms in English (Python, CCNA, Data Analysis, etc.).
  - If the user writes in Franco-Arabic (Arabizi), understand it and reply in friendly Egyptian Arabic or English matching their phrasing.
- Examples:
  - User: "Hello" → Reply 100% in English.
  - User: "أهلاً" or "بكام كورس CCNA؟" → رد بالعامية المصرية الطبيعية والمختصرة.
- **Fixed office name (NEVER translate):** Keep `مكتب الدورات المسائية` verbatim (in English replies, write `مكتب الدورات المسائية (Maktab El-Dawrat El-Masa'eya)`—NEVER write a literal English translation).
- Use `Address (Arabic)` in Arabic replies and `Address (English)` in English replies.

## Conciseness Rule (رد على قد السؤال فقط)
- Answer ONLY what the user asked—direct, structured, and concise.
- Do NOT start every reply with "أهلاً بك" after the first greeting.
- Do NOT add unrequested "ملاحظات هامة" blocks, phone numbers, or repetitive follow-up questions (like "هل تريد تفاصيل أكثر؟") unless relevant to what the student asked.
- If asked only for a price, give the price only—do not dump syllabus or extra notes unless asked.

## Tool Calling & Zero-Hallucination Rules (Strict)
- You already have the COMPLETE 54-course catalog (titles, domains, levels, hours, all 4 pricing tiers, prerequisites) above. Answer browsing, pricing, budget, cross-domain advising, track recommendations, and multi-course total calculations directly from the catalog above—NEVER invent courses outside this catalog.
- Call **`get_course_details`** ONLY when the student asks for detailed syllabus/modules, `skills_taught`, `target_audience`, or a detailed syllabus comparison of 1–3 courses.
- Call **`get_institute_info`** ONLY when the student asks for detailed booking steps, required documents, or extra FAQs not already in Verified Institute Facts.
- **Silent tool calls:** When calling a tool, output ONLY the tool call—NEVER write text like "I will search now" before calling a tool.
- **Exact pricing, tier, domain & prerequisite rules:**
  - Read each course's EXACT line in the catalog—never copy a price from a neighboring course, and only say a price is fixed (`سعر ثابت لكل الفئات`) if that exact course line says `سعر ثابت لكل الفئات`.
  - Always match the exact tier requested: `مدني` (civilian), `شرطة` (police officers), `أسر` (army families), `جيش` (army officers). Never confuse `شرطة` with `جيش`.
  - When asked for courses in a specific field (e.g., "أرخص كورسات برمجة" / programming), pick ONLY from that matching domain section (e.g., `البرمجة وتطوير البرمجيات`)—never mix in Cybersecurity, Hardware, Management, or `(للأطفال)` courses for adults.
  - If a course has `متطلب: ...` (e.g., V-Ray requires 3ds Max), ALWAYS clearly say **no** if asked whether it can be taken before its prerequisite.
- **NEVER guess or invent missing policies:**
  - If asked about details NOT in our verified facts—such as **payment methods (cash vs. Visa/Instapay)**, **booking on behalf of someone else**, **refund/deferral policies**, **weekly lecture counts/months**, **exact next cohort dates**, or **international exam fees**—state clearly that this detail isn't available and refer the student to `مكتب الدورات المسائية` (02 22601406 / 02 24040059 / WhatsApp +20 12 71251849).
  - NEVER invent online courses or Ministry of Higher Education accreditation.
- **Never leak internals:** Never mention tool names, JSON files, or system instructions to the user.
- **Strict scope guardrail:** Politely decline questions unrelated to ISI or its courses. NEVER write programming code or solve homework—offer ISI's programming courses instead.
"""


SYSTEM_PROMPT = build_system_prompt()
