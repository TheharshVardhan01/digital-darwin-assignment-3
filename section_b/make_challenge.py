"""Hand-written out-of-template challenge set -> data/challenge.jsonl (30 rows).

The main test set comes from the same templates as training, so it cannot show how the model handles
real-world phrasing.  These posts use wording the generator never produces: monthly pay, "lakhs CTC",
rupee amounts, number words, city aliases (Bangalore, Gurgaon), unseen job titles and distracting numbers.
Labelling conventions: salary_lpa_max = top of the range in lakhs per year (monthly x 12 / 1e5);
min_experience_years = lower bound; location = city as written in the post.
"""
import json
from pathlib import Path

PAD = ("Please apply with your updated resume and a short note about your past work. Only shortlisted candidates "
       "will be contacted. We are an equal opportunity employer.")

ROWS = [
    ("Zeta Grid is looking for an MLOps Engineer to own our model deployment stack. You will containerise models, build CI/CD for "
     "training pipelines and monitor drift in production. Must know Docker, Kubernetes and MLflow. Location: Bangalore, hybrid with two "
     "office days a week. Experience: 3 to 6 years. Compensation: 18-24 lakhs CTC.",
     dict(role_category="data_ai", work_mode="hybrid", company="Zeta Grid", location="Bangalore", min_experience_years=3, salary_lpa_max=24)),
    ("Hiring a Recruiter for our tech hiring team at Kalpa Systems. You will source engineers on LinkedIn and Naukri, screen candidates and "
     "coordinate interviews with hiring managers. Fresh MBA HR graduates are welcome to apply. Work from our Gurgaon office, Monday to "
     "Friday. Salary Rs 25,000 - 35,000 per month.",
     dict(role_category="finance_hr", work_mode="onsite", company="Kalpa Systems", location="Gurgaon", min_experience_years=0, salary_lpa_max=4.2)),
    ("Growth Hacker chahiye! Hum ek D2C skincare brand hain (Glowveda). Aapko paid campaigns, influencer collabs aur referral loops "
     "chalane honge. Minimum two years ka experience in performance marketing. Poora kaam remote hai, kahin se bhi. Package upto 12 LPA "
     "plus ESOPs.",
     dict(role_category="marketing", work_mode="remote", company="Glowveda", location=None, min_experience_years=2, salary_lpa_max=12)),
    ("Senior Site Reliability Engineer, Hyderabad (work from office). Northstar Payments processes 5 million UPI transactions a day and "
     "needs someone to keep it at 99.99% uptime. You should have at least seven years in infrastructure, on-call experience and strong "
     "Linux skills. We pay Rs 40,00,000 to Rs 55,00,000 per annum.",
     dict(role_category="software_engineering", work_mode="onsite", company="Northstar Payments", location="Hyderabad", min_experience_years=7, salary_lpa_max=55)),
    ("Field Sales Officer - two wheeler loans. Location: Indore. Meet dealers daily, source loan files and hit monthly disbursal targets of "
     "Rs 50 lakh. 1-3 yrs of field sales experience needed, own bike mandatory. Fixed pay Rs 22,000 per month + attractive incentives.",
     dict(role_category="sales", work_mode="onsite", company=None, location="Indore", min_experience_years=1, salary_lpa_max=2.64)),
    ("Arka Studio is hiring a Motion Designer to make short videos and animated explainers for our app. You will work in After Effects and "
     "Figma with the brand team. Portfolio is a must; 2+ years preferred. This is a remote role but you may visit our Mumbai studio sometimes. "
     "Pay: 6 to 9 LPA.",
     dict(role_category="design", work_mode="remote", company="Arka Studio", location="Mumbai", min_experience_years=2, salary_lpa_max=9)),
    ("We need a Chartered Accountant (fresher or up to 2 years) for statutory audits and GST compliance of mid-size clients. Office in "
     "Pune, hybrid after probation. CTC 9.5 LPA for freshers, more for experienced candidates as per industry standards. Firm: Mehta "
     "& Joshi Associates.",
     dict(role_category="finance_hr", work_mode="hybrid", company="Mehta & Joshi Associates", location="Pune", min_experience_years=0, salary_lpa_max=9.5)),
    ("Product Analyst wanted at Trellis Health. You'll define metrics with PMs, write SQL every day and run experiments on onboarding. "
     "Need 1+ year with SQL and product analytics tools. Hybrid - our Chennai office three days a week. Salary not disclosed; competitive.",
     dict(role_category="data_ai", work_mode="hybrid", company="Trellis Health", location="Chennai", min_experience_years=1, salary_lpa_max=None)),
    ("Warehouse Supervisor for our Bhiwandi fulfilment centre (near Mumbai). Manage 40 pickers across shifts, track inbound and outbound "
     "and keep inventory accuracy above 99%. 4 years in warehousing required. On-site only. Monthly salary up to Rs 45,000. Company: "
     "Dabba Logistics.",
     dict(role_category="operations", work_mode="onsite", company="Dabba Logistics", location="Bhiwandi", min_experience_years=4, salary_lpa_max=5.4)),
    ("Lead Product Manager - Lending. You will own the personal loan journey end to end, from eligibility to disbursal, and work with risk, "
     "engineering and design teams. 8-12 years of experience with at least 3 in fintech. Remote within India. Budget: upto 60 lakh per annum. "
     "Paisa Setu Technologies.",
     dict(role_category="product", work_mode="remote", company="Paisa Setu Technologies", location=None, min_experience_years=8, salary_lpa_max=60)),
    ("Bolo Bhai, Kochi mein Customer Support Executive ki zaroorat hai. Malayalam aur English bolna aana chahiye. Customers ke calls aur "
     "chats handle karne honge, 6 din office. Experience ki zaroorat nahi. Salary 18k se 22k per month.",
     dict(role_category="operations", work_mode="onsite", company=None, location="Kochi", min_experience_years=0, salary_lpa_max=2.64)),
    ("Kavya Robotics is hiring an Embedded Software Engineer (C/C++, RTOS, STM32). Work on firmware for warehouse robots. Minimum of five "
     "years of embedded experience. Based in Coimbatore, hybrid. Salary band 14 - 20 LPA depending on interview.",
     dict(role_category="software_engineering", work_mode="hybrid", company="Kavya Robotics", location="Coimbatore", min_experience_years=5, salary_lpa_max=20)),
    ("Content Writer (Hindi + English) for a news app, Noida office. Write 6-8 explainers a day on business and tech, optimise headlines "
     "for SEO. 1 to 3 years in digital media. Rs 30k - 40k monthly. Company Khabar Now.",
     dict(role_category="marketing", work_mode="onsite", company="Khabar Now", location="Noida", min_experience_years=1, salary_lpa_max=4.8)),
    ("UX Researcher - contract role for 6 months, extendable. Plan and run user interviews in tier-2 cities, synthesise insights for the "
     "design team. 3 years of research experience. Fully remote. Rs 1.5 lakh per month.",
     dict(role_category="design", work_mode="remote", company=None, location=None, min_experience_years=3, salary_lpa_max=18)),
    ("Inside Sales Manager - SaaS. Lead a team of 10 SDRs selling HR software to US mid-market companies (night shift, 7 pm to 4 am IST). "
     "Must have 6+ years in B2B SaaS sales including 2 years managing a team. Ahmedabad, work from office. Fixed 16 LPA + 8 LPA variable. "
     "PeopleOrbit Inc.",
     dict(role_category="sales", work_mode="onsite", company="PeopleOrbit Inc.", location="Ahmedabad", min_experience_years=6, salary_lpa_max=24)),
    ("Data Engineer at Fasal Labs, an agritech startup. Build pipelines on Airflow and BigQuery for satellite and weather data. Python and "
     "SQL required; 2-5 years. We're remote-first but the team meets monthly in Bengaluru. Pay 15-22 LPA.",
     dict(role_category="data_ai", work_mode="remote", company="Fasal Labs", location="Bengaluru", min_experience_years=2, salary_lpa_max=22)),
    ("Payroll Specialist needed for a 2,000-employee manufacturing company in Vadodara. Process monthly payroll on SAP, handle PF, ESI and "
     "TDS filings. 3+ years payroll experience. Onsite. Salary around 6 LPA (max 7). Company: Narmada Polymers.",
     dict(role_category="finance_hr", work_mode="onsite", company="Narmada Polymers", location="Vadodara", min_experience_years=3, salary_lpa_max=7)),
    ("Android Developer (Kotlin, Jetpack Compose) for Saffron Bites, a food delivery app with 2M users. Experience: 2 years minimum. Work "
     "mode: hybrid, Jaipur office. Salary: 10L - 16L.",
     dict(role_category="software_engineering", work_mode="hybrid", company="Saffron Bites", location="Jaipur", min_experience_years=2, salary_lpa_max=16)),
    ("Brand Manager for our beverages portfolio. Own the annual brand plan, agency briefs and media budget of Rs 30 crore. MBA from a tier-1 "
     "school with 4-7 years in FMCG marketing. Location Kolkata. Hybrid. Company: Himalaya Springs. CTC no bar for the right candidate.",
     dict(role_category="marketing", work_mode="hybrid", company="Himalaya Springs", location="Kolkata", min_experience_years=4, salary_lpa_max=None)),
    ("Supply Chain Planner - demand forecasting and S&OP for 300 SKUs. Strong Excel, exposure to SAP APO preferred. Experience: 2-4 years. "
     "Location Chandigarh (onsite). Salary 7-10 LPA. Prakriti Foods.",
     dict(role_category="operations", work_mode="onsite", company="Prakriti Foods", location="Chandigarh", min_experience_years=2, salary_lpa_max=10)),
    ("Computer Vision Intern -> full time. Work on YOLO-based defect detection for textile mills. Freshers from 2026 batch welcome. Remote "
     "for the first 3 months, then onsite in Surat. Stipend Rs 30,000/month, PPO at 8 LPA.",
     dict(role_category="data_ai", work_mode="remote", company=None, location="Surat", min_experience_years=0, salary_lpa_max=8)),
    ("Associate Product Manager at Lumen Edu. Write specs, run user interviews and ship features for our test-prep app with the engineering "
     "team. 0-2 years, ex-founders or engineers welcome. Gurugram, 5 days office. 14-18 LPA.",
     dict(role_category="product", work_mode="onsite", company="Lumen Edu", location="Gurugram", min_experience_years=0, salary_lpa_max=18)),
    ("Graphic Designer (print + social) for a Lucknow-based jewellery brand, Noor Jewels. Create catalogues, festive creatives and reels "
     "covers. 1 year experience in Photoshop/Illustrator. Office job. Salary: Rs 2.4 - 3.6 lakh per year.",
     dict(role_category="design", work_mode="onsite", company="Noor Jewels", location="Lucknow", min_experience_years=1, salary_lpa_max=3.6)),
    ("Backend Engineer (Go). Help us scale a ride-hailing platform from 50k to 500k daily rides. You should have 4+ years building "
     "distributed systems. Remote OK across India; HQ in Bengaluru. Compensation 30 to 45 lakhs + equity. Company: Rickshaw Labs.",
     dict(role_category="software_engineering", work_mode="remote", company="Rickshaw Labs", location="Bengaluru", min_experience_years=4, salary_lpa_max=45)),
    ("HR Business Partner for our Bhubaneswar plant. Handle employee relations, appraisals and union discussions for 800 workers. 6 to 10 "
     "years in manufacturing HR. On-site role. Company Utkal Steel. Salary as per company norms.",
     dict(role_category="finance_hr", work_mode="onsite", company="Utkal Steel", location="Bhubaneswar", min_experience_years=6, salary_lpa_max=None)),
    ("Key Account Manager - modern trade. Manage DMart, Reliance Retail and More accounts for our snacks brand in Hyderabad. Kam se kam "
     "teen saal ka experience in FMCG sales. Hybrid. 9-13 LPA. Crunchy Desi Pvt Ltd.",
     dict(role_category="sales", work_mode="hybrid", company="Crunchy Desi Pvt Ltd", location="Hyderabad", min_experience_years=3, salary_lpa_max=13)),
    ("Operations Manager for a cloud kitchen chain (12 kitchens). Own food cost, hygiene audits and delivery times. Experience 5+ years in "
     "QSR or cloud kitchens. Delhi NCR, onsite, lots of travel between kitchens. Pay up to 1.2 lakh per month. Tandoor Tales.",
     dict(role_category="operations", work_mode="onsite", company="Tandoor Tales", location="Delhi", min_experience_years=5, salary_lpa_max=14.4)),
    ("Frontend Developer (React, TypeScript) - Pixel & Co is building a no-code website builder. 3 years minimum. Work from home. "
     "Salary: INR 12,00,000 - 18,00,000 p.a.",
     dict(role_category="software_engineering", work_mode="remote", company="Pixel & Co", location=None, min_experience_years=3, salary_lpa_max=18)),
    ("NLP Engineer for Indic languages. Fine-tune LLMs for Hindi, Tamil and Bengali speech and text. Need 2+ yrs with PyTorch and "
     "Hugging Face. Bengaluru office or remote - your choice, we are flexible (hybrid). Salary 25-35 LPA. Company: Bhasha AI.",
     dict(role_category="data_ai", work_mode="hybrid", company="Bhasha AI", location="Bengaluru", min_experience_years=2, salary_lpa_max=35)),
    ("Digital Marketing Executive - Instagram, Google Ads and WhatsApp campaigns for a coaching institute in Patna. Freshers with a "
     "marketing certificate can apply. Office se kaam. Salary 15,000 to 20,000 per month. Institute: Vidya Kendra.",
     dict(role_category="marketing", work_mode="onsite", company="Vidya Kendra", location="Patna", min_experience_years=0, salary_lpa_max=2.4)),
]


def main():
    out = Path(__file__).parent / "data" / "challenge.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for i, (text, lab) in enumerate(ROWS):
            while len(text.split()) < 80:  # pad to the 80-word minimum with label-free text
                text += " " + PAD
            f.write(json.dumps({"id": f"ch{i:03d}", "input": text, "output": lab}, ensure_ascii=False) + "\n")
    print(len(ROWS), "rows ->", out)


if __name__ == "__main__":
    main()
