"""Generate synthetic Indian job posts with exact labels.

Why templates instead of an LLM?  Every label is chosen *first* and the text is
rendered from it, so labels are correct by construction (no LLM labelling noise),
generation is free, fast and reproducible (fixed seed).  Variety comes from many
phrasings per field (e.g. "12-18 LPA", "upto 18 lakh p.a.", "CTC: 18L max"),
English + Hinglish sentences, and fields that are deliberately left out (-> null).

Usage: python make_data.py --out data --seed 7
"""
import argparse
import json
import random
from pathlib import Path

ROLES = {
    "software_engineering": ["Backend Engineer", "SDE-2", "Full Stack Developer", "Android Developer", "Java Developer", "DevOps Engineer", "Frontend Engineer (React)"],
    "data_ai": ["Data Scientist", "ML Engineer", "Data Analyst", "Computer Vision Engineer", "NLP Engineer", "Data Engineer"],
    "product": ["Product Manager", "Associate Product Manager", "Senior Product Manager", "Product Owner"],
    "design": ["UI/UX Designer", "Product Designer", "Graphic Designer", "Visual Designer"],
    "sales": ["Inside Sales Executive", "Business Development Manager", "Key Account Manager", "Sales Associate"],
    "marketing": ["Digital Marketing Executive", "Content Marketer", "SEO Specialist", "Performance Marketing Manager", "Brand Manager"],
    "operations": ["Operations Executive", "Supply Chain Analyst", "Warehouse Manager", "Customer Support Lead"],
    "finance_hr": ["Accountant", "HR Generalist", "Talent Acquisition Specialist", "Financial Analyst", "Payroll Executive"],
}
DUTIES = {
    "software_engineering": ["build and maintain REST APIs", "write clean, tested code", "review pull requests", "improve system performance", "ship features end to end", "naye microservices design karna"],
    "data_ai": ["build ML models", "clean and analyse large datasets", "deploy models to production", "create dashboards for business teams", "run A/B test analysis", "data pipelines ko own karna"],
    "product": ["write PRDs", "prioritise the roadmap", "talk to customers every week", "work closely with engineering and design", "define success metrics", "user problems ko deeply samajhna"],
    "design": ["create wireframes and prototypes", "run usability tests", "maintain the design system", "work in Figma daily", "design mobile-first flows", "brand ke liye visuals banana"],
    "sales": ["generate new leads", "close deals with SMB clients", "meet monthly targets", "manage the CRM pipeline", "do client demos", "field visits karna"],
    "marketing": ["run Google and Meta ad campaigns", "plan social media content", "improve SEO rankings", "track CAC and ROAS", "write blogs and newsletters", "campaigns ka budget manage karna"],
    "operations": ["manage daily dispatch", "coordinate with vendors", "track inventory", "reduce delivery delays", "handle escalations", "SOPs follow karwana"],
    "finance_hr": ["manage payroll and compliance", "do monthly closing and GST filing", "run end-to-end hiring", "handle employee onboarding", "prepare MIS reports", "vendor payments track karna"],
}
SKILLS = {
    "software_engineering": ["Java", "Python", "Node.js", "Go", "Kubernetes", "AWS", "SQL", "React"],
    "data_ai": ["Python", "PyTorch", "SQL", "Spark", "scikit-learn", "Tableau", "LLMs", "OpenCV"],
    "product": ["Jira", "SQL", "analytics", "stakeholder management", "user research"],
    "design": ["Figma", "Adobe XD", "Illustrator", "prototyping", "typography"],
    "sales": ["negotiation", "CRM tools", "cold calling", "B2B sales", "Hindi and English communication"],
    "marketing": ["Google Ads", "Meta Ads", "SEO", "Canva", "GA4", "copywriting"],
    "operations": ["Excel", "SAP", "vendor management", "logistics", "process improvement"],
    "finance_hr": ["Tally", "Excel", "GST", "labour laws", "Zoho People", "recruiting"],
}
COMPANIES = ["Zentrix Labs", "Nimbus Fintech", "Kirana Kart", "Shakti Logistics", "Pixelmint Studio", "Arogya Health Tech", "Vayu Mobility",
             "Bharat EduSpark", "Tarang Media", "Sutra Analytics", "Ganga Foods", "Orbitwise Software", "Chaiwala Ventures", "Megh Cloud",
             "Lakshya Consulting", "Prism Retail", "Neev Infra", "Kavach Security", "Saarthi HR Services", "Udaan Agritech", "Rangoli Designs",
             "Yatra Junction", "Pulse Pharma", "Tejas Robotics", "Indigo Byte", "Mitti Organics", "Sangam Bank Tech", "QuickPaisa", "BlueLotus AI", "Dhruv Motors"]
CITIES = ["Bengaluru", "Mumbai", "Pune", "Hyderabad", "Chennai", "Gurugram", "Noida", "Delhi", "Kolkata", "Ahmedabad", "Jaipur", "Kochi", "Indore", "Chandigarh", "Vadodara", "Lucknow", "Coimbatore", "Bhubaneswar"]
PERKS = ["Health insurance for family.", "Flexible leave policy.", "ESOPs for early team members.", "Free lunch on office days.",
         "Learning budget of Rs 20,000 per year.", "Achha team culture aur fast growth.", "Quarterly offsites.", "Laptop and internet allowance."]
FILLER = ["We are a fast-growing team backed by top investors.", "Hum ek chhoti par tezi se badhti team hain.", "Our customers are spread across 200+ cities.",
          "You will report to the team lead.", "Interview process has 3 rounds.", "Immediate joiners preferred.", "Notice period up to 30 days is fine.",
          "Diversity candidates are encouraged to apply.", "Apply karne ke liye apna CV share karein.", "Shortlisted candidates will get a call within a week."]


def fmt_num(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def exp_phrase(rng, e):
    if e == 0:
        return rng.choice(["Freshers welcome.", "Freshers can apply.", "0 years experience required, freshers bhi apply kar sakte hain.", "Experience: 0-1 years."])
    hi = e + rng.choice([1, 2, 3, 5])
    return rng.choice([f"Experience: {e}-{hi} years.", f"Minimum {e} years of experience.", f"{e}+ yrs experience required.",
                       f"Kam se kam {e} saal ka experience chahiye.", f"Looking for someone with {e} to {hi} years in a similar role.", f"Exp: {e}+ years."])


def sal_phrase(rng, mx):
    lo = max(1.0, round(mx * rng.choice([0.5, 0.6, 0.7, 0.8]), 1))
    m, l = fmt_num(mx), fmt_num(lo)
    return rng.choice([f"Salary: {l}-{m} LPA.", f"CTC upto {m} LPA.", f"Budget {l} to {m} lakh per annum.", f"Package: Rs {l}L - {m}L p.a.",
                       f"Salary {m} LPA tak mil sakta hai.", f"Compensation: {l}-{m} LPA + incentives.", f"Offering up to INR {m} lakhs per annum."])


def mode_phrase(rng, mode, city):
    where = city or "our office"
    return {
        "onsite": rng.choice([f"This is a work from office role in {where}.", f"Full-time onsite, 5 days a week at {where}.", f"Office se kaam karna hoga ({where}), 5 days."]),
        "hybrid": rng.choice([f"Hybrid: 3 days a week from our {where} office.", f"Hybrid work model, {where} office twice a week.", f"Hybrid role - kuch din office ({where}), baaki WFH."]),
        "remote": rng.choice(["Fully remote role, work from anywhere in India.", "100% WFH.", "Remote position - ghar se kaam.", "Remote-first team, no office visits needed."]),
    }[mode]


def make_row(rng, idx):
    cat = rng.choice(list(ROLES))
    title = rng.choice(ROLES[cat])
    mode = rng.choices(["onsite", "hybrid", "remote"], [0.4, 0.35, 0.25])[0]
    # Each field is dropped with some probability so the model learns to output null.
    company = rng.choice(COMPANIES) if rng.random() > 0.12 else None
    city = rng.choice(CITIES) if (mode != "remote" or rng.random() < 0.4) and rng.random() > 0.1 else None
    exp = rng.choice([0, 0, 1, 2, 2, 3, 3, 4, 5, 6, 7, 8, 10]) if rng.random() > 0.15 else None
    sal = None
    if rng.random() > 0.2:
        base = {0: 4, 1: 5, 2: 7, 3: 10, 4: 12, 5: 15, 6: 18, 7: 22, 8: 25, 10: 35}.get(exp if exp is not None else 3, 10)
        sal = round(base * rng.uniform(0.8, 1.6) * 2) / 2  # nearest 0.5 LPA
    show_mode = rng.random() > 0.1
    out = {"role_category": cat, "work_mode": mode if show_mode else None, "company": company, "location": city,
           "min_experience_years": exp, "salary_lpa_max": sal}

    hiring = f"{company} is hiring" if company else rng.choice(["We are hiring", "Hiring alert", "Urgent opening"])
    loc_txt = f" in {city}" if city and not show_mode else ""
    if city and show_mode and mode == "remote":
        loc_txt = f" (team based in {city})"
    parts = [f"{hiring}: {title}{loc_txt}!" if rng.random() < 0.5 else f"{hiring} a {title}{loc_txt}."]
    duties = rng.sample(DUTIES[cat], 3)
    parts.append(rng.choice(["You will ", "Your role: ", "Aapka kaam hoga: "]) + ", ".join(duties[:2]) + " and " + duties[2] + ".")
    parts.append("Skills: " + ", ".join(rng.sample(SKILLS[cat], min(4, len(SKILLS[cat])))) + ".")
    if exp is not None:
        parts.append(exp_phrase(rng, exp))
    if show_mode:
        parts.append(mode_phrase(rng, mode, city if mode != "remote" else None))
        if city and mode == "onsite" and rng.random() < 0.3:
            parts.append(f"Location: {city}.")
    if sal is not None:
        parts.append(sal_phrase(rng, sal))
    extras = rng.sample(PERKS, 2) + rng.sample(FILLER, 5)
    rng.shuffle(extras)
    tail = parts[1:]
    rng.shuffle(tail)  # headline first, other sentences in random order
    text = " ".join(parts[:1] + tail)
    for e in extras:  # pad to 80-200 words; filler never contains label information
        if len(text.split()) >= rng.randint(85, 150):
            break
        text += " " + e
    while len(text.split()) < 80:
        text += " " + rng.choice(FILLER)
    return {"id": f"jp{idx:05d}", "input": text, "output": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    rows, seen = [], set()
    i = 0
    while len(rows) < 1900:
        r = make_row(rng, i)
        i += 1
        if r["input"] in seen or len(r["input"].split()) > 200:
            continue
        seen.add(r["input"])
        rows.append(r)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, chunk in [("train", rows[:1500]), ("val", rows[1500:1700]), ("test", rows[1700:1900])]:
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in chunk:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print({k: n for k, n in [("train", 1500), ("val", 200), ("test", 200)]}, "written to", out)


if __name__ == "__main__":
    main()
