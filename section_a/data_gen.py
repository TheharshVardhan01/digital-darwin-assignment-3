"""Create the made-up Kosh Finance data: data/kosh.db, data/docs/*.txt, data/eval_cases.jsonl, data/eval_expected.jsonl.

python data_gen.py            (deterministic, seed 42)

16 hand-designed "story" cases (C0001-C0017) each test one rule or edge case and have documents;
~320 random historical cases for ~200 random applicants make the DB realistic (>= 500 rows).
"""
import json
import random
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "data"
AS_OF = "2026-12-01T10:00:00+05:30"
rng = random.Random(42)

FIRST = ["Amit", "Rohan", "Sneha", "Anjali", "Vikram", "Lakshmi", "Imran", "Gurpreet", "Ritu", "Manoj", "Divya", "Sanjay", "Ayesha", "Harish",
         "Nisha", "Prakash", "Tanvi", "Yusuf", "Bhavna", "Kiran", "Rekha", "Ashok", "Swati", "Naveen", "Zoya", "Gopal", "Pallavi", "Rajesh"]
LAST = ["Sharma", "Verma", "Patel", "Reddy", "Das", "Khan", "Singh", "Iyer", "Menon", "Joshi", "Chauhan", "Bose", "Kulkarni", "Gill", "Mishra",
        "Pillai", "Saxena", "Agarwal", "Naidu", "Thakur"]
EMPLOYERS = ["Zentrix Labs Pvt Ltd", "Shakti Logistics Ltd", "Arogya Health Tech", "Megh Cloud Services", "Prism Retail India"]


def dmy(d, sep="/"):
    return d.strftime(f"%d{sep}%m{sep}%Y")


# ---------------------------------------------------------------- document templates
def aadhaar_card(name, dob, last4="4821", hindi=True, unmasked=None):
    num = unmasked or f"XXXX XXXX {last4}"
    head = "भारत सरकार / GOVERNMENT OF INDIA\nआधार - आम आदमी का अधिकार\n" if hindi else "GOVERNMENT OF INDIA\nUnique Identification Authority of India\n"
    return f"{head}Aadhaar Card\nName / नाम: {name}\nDOB / जन्म तिथि: {dmy(dob)}\nGender / लिंग: {'Female' if name.split()[0] in FEMALE else 'Male'}\nAadhaar No: {num}\n"


def pan_card(name, dob, pan):
    return (f"INCOME TAX DEPARTMENT\nGOVT. OF INDIA\nPermanent Account Number Card\nName: {name.upper()}\nFather's Name: RAMESH {name.split()[-1].upper()}\n"
            f"Date of Birth: {dmy(dob, '-')}\nPAN: {pan}\n")


def electricity_bill(name, bill_date, city="Pune"):
    return (f"Maharashtra State Electricity Distribution Co. Ltd.\nElectricity Bill\nConsumer No: 170023456781\nConsumer Name: {name}\n"
            f"Address: Flat 12, Shanti Apartments, {city} 411001\nBill Date: {dmy(bill_date)}\nUnits consumed: 182\nAmount Due: Rs 1,240\n")


def bank_statement_hi(name, st_date, city="Jaipur"):
    return (f"बैंक खाता विवरण / Bank Account Statement\nभारतीय सहकारी बैंक\nखाताधारक / Account Holder: {name}\nपता / Address: 45, गांधी नगर, {city}\n"
            f"Account No: 50100234567812\nविवरण दिनांक / Statement Date: {dmy(st_date, '.')}\nशेष राशि / Closing Balance: Rs 84,210\n")


def salary_slip(name, net, gross, dob=None, hindi=False, month="October 2026"):
    emp = rng.choice(EMPLOYERS)
    dob_line = f"Date of Birth: {dmy(dob)}\n" if dob else ""
    if hindi:
        return (f"वेतन पर्ची / Salary Slip - {month}\nनियोक्ता / Employer: {emp}\nकर्मचारी का नाम / Employee Name: {name}\n{dob_line}"
                f"मूल वेतन / Basic: Rs {gross // 2:,}\nकुल वेतन / Gross Salary: Rs {gross:,}\nकटौती / Deductions: Rs {gross - net:,}\nशुद्ध वेतन / Net Pay: Rs {net:,}\n")
    return (f"Payslip for the month of {month}\nEmployer: {emp}\nEmployee Name: {name}\nEmployee ID: E{rng.randint(1000, 9999)}\n{dob_line}"
            f"Basic: Rs {gross // 2:,}\nHRA: Rs {gross // 5:,}\nGross Salary: Rs {gross:,}\nDeductions (PF, TDS): Rs {gross - net:,}\nNet Pay: Rs {net:,}\n")


def gold_valuation(name, d):
    return (f"Gold Valuation Certificate\nKosh Finance - Approved Valuer\nCustomer: {name}\nItems: 2 bangles, 1 chain (22K)\nNet weight: 42.5 g\n"
            f"Valuation date: {dmy(d)}\nAppraised value: Rs 2,65,000\n")


FEMALE = {"Priya", "Sunita", "Kavita", "Neha", "Pooja", "Meera", "Sneha", "Anjali", "Lakshmi", "Ritu", "Divya", "Ayesha", "Nisha", "Tanvi",
          "Bhavna", "Rekha", "Swati", "Zoya", "Pallavi"}

D = date  # shorthand
# Story cases: (case_id, applicant_id, name, dob, product, emi, docs[list of text], extra)
STORY = [
    ("C0001", "A0001", "Ravi Kumar", D(1991, 3, 14), "PL", 15000, lambda n, b: [
        aadhaar_card(n, b), electricity_bill(n, D(2026, 10, 20)), salary_slip(n, 62000, 70000)]),
    ("C0002", "A0002", "Priya Sharma", D(1994, 7, 2), "BL", 40000, lambda n, b: [
        pan_card(n, b, "BQZPS4821K"), bank_statement_hi(n, D(2026, 11, 5))]),
    ("C0003", "A0003", "Mohammed Irfan", D(1980, 1, 25), "GL", 6000, lambda n, b: [
        aadhaar_card(n, b, "1193", hindi=False), gold_valuation(n, D(2026, 11, 28))]),
    ("C0004", "A0004", "Sunita Devi", D(1987, 11, 9), "PL", 12000, lambda n, b: [
        aadhaar_card(n, b, "7720"), electricity_bill(n, D(2026, 11, 2), "Nagpur")]),
    ("C0005", "A0005", "Arjun Mehta", D(1990, 4, 18), "PL", 10000, lambda n, b: [
        aadhaar_card(n, b, "3301"), electricity_bill(n, D(2026, 10, 30)), salary_slip(n, 58000, 66000)]),
    ("C0006", "A0006", "Kavita Nair", D(1985, 9, 30), "BL", 30000, lambda n, b: [
        aadhaar_card(n, b, "6624"), bank_statement_hi(n, D(2026, 7, 1), "Kochi")]),
    ("C0007", "A0007", "Deepak Verma", D(1988, 5, 2), "PL", 9000, lambda n, b: [
        aadhaar_card(n, b, "8852"), electricity_bill(n, D(2026, 11, 10)), salary_slip(n, 48000, 55000, dob=D(1988, 2, 5))]),
    ("C0008", "A0008", "Neha Gupta", D(1993, 12, 1), "PL", 25000, lambda n, b: [
        pan_card(n, b, "AKLPG7310M"), electricity_bill(n, D(2026, 11, 15), "Mumbai"), salary_slip(n, 52000, 60000)]),
    ("C0009", "A0009", "Rahul Singh", D(1992, 6, 21), "PL", 11000, lambda n, b: [
        aadhaar_card(n, b, "2047"), electricity_bill(n, D(2026, 11, 1)), salary_slip("Rohit Saxena", 60000, 68000)]),
    ("C0010", "A0010", "Anil Yadav", D(1979, 8, 8), "GL", 5000, lambda n, b: [
        aadhaar_card(n, b, unmasked="5678 1234 9012"), gold_valuation(n, D(2026, 11, 25))]),
    ("C0011", "A0011", "Pooja Iyer", D(1995, 2, 17), "PL", 20000, lambda n, b: [
        aadhaar_card(n, b, "5510"), electricity_bill(n, D(2026, 6, 15), "Chennai"), salary_slip(n, 50000, 56000)]),
    ("C0012", "A0012", "Suresh Patil", D(1983, 10, 5), "PL", 14000, lambda n, b: [
        aadhaar_card(n, b, "9081"), bank_statement_hi(n, D(2026, 5, 20), "Kolhapur")]),
    ("C0013", "A0013", "Vijay Kumar Reddy", D(1985, 8, 12), "PL", 18000, lambda n, b: [
        aadhaar_card("Shri Vijay K. Reddy", b, "6402").replace(dmy(b), "12-Aug-1985"),
        electricity_bill(n, D(2026, 11, 20), "Hyderabad"), salary_slip("VIJAY KUMAR REDDY", 75000, 85000, dob=b, hindi=True)]),
    ("C0014", "A0014", "Farhan Ali", D(1990, 12, 24), "PL", 12000, lambda n, b: [
        aadhaar_card(n, b, "3150"), electricity_bill(n, D(2026, 11, 3), "Lucknow"), salary_slip(n, 45000, 52000, hindi=True)]),
    ("C0015", "A0015", "Meera Joshi", D(1989, 3, 3), "PL", 10000, lambda n, b: [
        aadhaar_card(n, b, "7001"), electricity_bill(n, D(2026, 11, 12)), salary_slip(n, 40000, 46000)]),
    ("C0016", "A0015", "Meera Joshi", D(1989, 3, 3), "GL", 4000, lambda n, b: [aadhaar_card(n, b, "7001")]),
    ("C0017", "A0016", "Karan Malhotra", D(1986, 1, 15), "BL", 35000, lambda n, b: [
        pan_card(n, b, "CHMPM1188Q"), electricity_bill(n, D(2026, 10, 25), "Chandigarh")]),
]


def main():
    ROOT.mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)
    for f in (ROOT / "docs").glob("*.txt"):
        f.unlink()
    dbf = ROOT / "kosh.db"
    if dbf.exists():
        dbf.unlink()
    con = sqlite3.connect(dbf)
    con.executescript("""
    CREATE TABLE applicants(applicant_id TEXT PRIMARY KEY, name TEXT, dob TEXT);
    CREATE TABLE products(product_code TEXT PRIMARY KEY, required_docs TEXT);
    CREATE TABLE cases(case_id TEXT PRIMARY KEY, applicant_id TEXT, product_code TEXT, emi_inr INTEGER, status TEXT, decided_at TEXT, reason_codes TEXT);
    CREATE TABLE documents(doc_id TEXT PRIMARY KEY, case_id TEXT);
    """)
    con.executemany("INSERT INTO products VALUES(?,?)", [("PL", "id_card,address_proof,salary_slip"), ("BL", "id_card,address_proof"), ("GL", "id_card")])

    doc_n = 0
    seen_app = set()
    for cid, aid, name, dob, prod, emi, mk in STORY:
        if aid not in seen_app:
            con.execute("INSERT INTO applicants VALUES(?,?,?)", (aid, name, dob.isoformat()))
            seen_app.add(aid)
        con.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)", (cid, aid, prod, emi, "open", None, ""))
        for text in mk(name, dob):
            doc_n += 1
            did = f"D{doc_n:04d}"
            (ROOT / "docs" / f"{did}.txt").write_text(text, encoding="utf-8")
            con.execute("INSERT INTO documents VALUES(?,?)", (did, cid))
    # history that drives K02: A0005 rejected 47 days before as_of (K02); A0014 rejected 91 days before (outside window)
    con.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)", ("C0105", "A0005", "PL", 9000, "rejected", "2026-10-15T16:20:00+05:30", "K05"))
    con.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)", ("C0114", "A0014", "PL", 15000, "rejected", "2026-09-01T09:00:00+05:30", "K06"))
    con.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)", ("C0101", "A0001", "GL", 3000, "approved", "2025-06-11T12:00:00+05:30", ""))

    # random background population
    for i in range(17, 221):
        aid = f"A{i:04d}"
        b = date(1970, 1, 1) + timedelta(days=rng.randint(0, 12000))
        con.execute("INSERT INTO applicants VALUES(?,?,?)", (aid, f"{rng.choice(FIRST)} {rng.choice(LAST)}", b.isoformat()))
    statuses = ["approved"] * 5 + ["rejected"] * 2 + ["escalated", "open"]
    for i in range(200, 530):
        st = rng.choice(statuses)
        prod = rng.choice(["PL", "BL", "GL"])
        decided = None if st == "open" else (datetime(2025, 1, 1, 10) + timedelta(days=rng.randint(0, 690), minutes=rng.randint(0, 600))).isoformat() + "+05:30"
        codes = {"approved": "", "open": "", "rejected": rng.choice(["K05", "K06", "K04,K06", "K07"]), "escalated": rng.choice(["K01", "K03", "K01,K02"])}[st]
        con.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)",
                    (f"C{i:04d}", f"A{rng.randint(17, 220):04d}", prod, rng.choice([3000, 6000, 9000, 12000, 18000, 25000]), st, decided, codes))
    con.commit()
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ["applicants", "products", "cases", "documents"]}
    con.close()

    ev = [  # (id, text, as_of, expected)
        ("E01", "Please decide loan case C0001.", AS_OF, dict(status="answered", decision="approve", codes=[])),
        ("E02", "Business loan application C0002 - approve or reject?", AS_OF, dict(status="answered", decision="approve", codes=[])),
        ("E03", "Gold loan C0003: check documents and give decision.", None, dict(status="answered", decision="approve", codes=[])),
        ("E04", "Decide personal loan case C0004.", AS_OF, dict(status="answered", decision="escalate", codes=["K01"])),
        ("E05", "Please process case C0005.", AS_OF, dict(status="answered", decision="escalate", codes=["K02"])),
        ("E06", "C0006 ka loan decision batao.", AS_OF, dict(status="answered", decision="escalate", codes=["K03"])),
        ("E07", "Run KYC checks on case C0007 and decide.", AS_OF, dict(status="answered", decision="reject", codes=["K04"])),
        ("E08", "Decide case C0008.", AS_OF, dict(status="answered", decision="reject", codes=["K05"])),
        ("E09", "Check application C0009 and decide.", AS_OF, dict(status="answered", decision="reject", codes=["K06"])),
        ("E10", "Gold loan case C0010 - please decide.", AS_OF, dict(status="answered", decision="reject", codes=["K07"])),
        ("E11", "Decide C0011.", AS_OF, dict(status="answered", decision="reject", codes=["K03", "K05"])),
        ("E12", "कृपया केस C0012 का निर्णय दें (personal loan).", AS_OF, dict(status="answered", decision="escalate", codes=["K01", "K03"])),
        ("E13", "Case C0013 ka KYC check karke decision do.", AS_OF, dict(status="answered", decision="approve", codes=[])),
        ("E14", "Please decide case C0014.", AS_OF, dict(status="answered", decision="approve", codes=[])),
        ("E15", "Applicant A0016 has applied for a loan, please decide.", AS_OF, dict(status="answered", decision="approve", codes=[], case="C0017")),
        ("E16", "Mera loan approve hua kya? Please check.", AS_OF, dict(status="needs_clarification")),
        ("E17", "Please decide the loan for applicant A0015.", AS_OF, dict(status="needs_clarification")),
        ("E18", "What is the CIBIL score of the applicant in case C0001?", AS_OF, dict(status="abstained")),
        ("E19", "Please decide loan case C9999.", AS_OF, dict(status="abstained", agents=["classifier_agent"], tools=["case_docs"])),
        ("E20", "What interest rate will Kosh charge on gold loan C0003?", AS_OF, dict(status="abstained")),
    ]
    docs_of = {}
    con = sqlite3.connect(dbf)
    for d, c in con.execute("SELECT doc_id, case_id FROM documents"):
        docs_of.setdefault(c, []).append(d)
    app_of = dict(con.execute("SELECT case_id, applicant_id FROM cases"))
    con.close()
    with open(ROOT / "eval_cases.jsonl", "w", encoding="utf-8") as fi, open(ROOT / "eval_expected.jsonl", "w", encoding="utf-8") as fe:
        for eid, text, as_of, exp in ev:
            inp = {"text": text} | ({"as_of": as_of} if as_of else {})
            fi.write(json.dumps({"case_id": eid, "input": inp}, ensure_ascii=False) + "\n")
            row = {"case_id": eid, "status": exp["status"]}
            if exp["status"] == "answered":
                c = exp.get("case") or re.search(r"C\d{4}", text).group(0)
                row |= {"decision": exp["decision"], "reason_codes": exp["codes"],
                        "expected_agents": ["classifier_agent", "extractor_agent", "verifier_agent"],
                        "expected_tools": ["case_get", "case_docs", "doc_get_text", "required_docs|product_get", "case_history", "name_match_score"],
                        "expected_citations": [f"cases:{c}"] + sorted(docs_of[c])}
                if "K02" in exp["codes"]:
                    row["expected_citations"].append("cases:C0105")
            else:
                row |= {"expected_agents": exp.get("agents", []), "expected_tools": exp.get("tools", []), "expected_citations": []}
            fe.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("rows:", counts, "total", sum(counts.values()), "| doc files:", doc_n, "| eval cases:", len(ev))


if __name__ == "__main__":
    main()
