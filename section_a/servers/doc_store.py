"""MCP server `doc_store` (stdio): case documents and product definitions.

Tools: case_docs, doc_get_text, product_get.  Document text is returned with every 12-digit
number masked, so an Aadhaar number can never reach the LLM, the trace or the output.
"""
import json

from mcp.server import MCPServer

from servers.common import connect, docs_dir, find_and_mask_aadhaar, split_csv

mcp = MCPServer("doc_store")


@mcp.tool(description="List the document IDs uploaded for a loan case.")
def case_docs(case_id: str) -> str:
    with connect() as con:
        rows = con.execute("SELECT doc_id FROM documents WHERE case_id=? ORDER BY doc_id", (case_id,)).fetchall()
        exists = con.execute("SELECT 1 FROM cases WHERE case_id=?", (case_id,)).fetchone() is not None
    return json.dumps({"case_id": case_id, "case_exists": exists, "doc_ids": [r["doc_id"] for r in rows]})


@mcp.tool(description="Get the text of one document (Aadhaar numbers masked). Also says if an unmasked Aadhaar was present.")
def doc_get_text(doc_id: str) -> str:
    path = docs_dir() / f"{doc_id}.txt"
    if not path.exists():
        return json.dumps({"doc_id": doc_id, "error": "document file not found"})
    text, unmasked = find_and_mask_aadhaar(path.read_text(encoding="utf-8", errors="replace"))
    return json.dumps({"doc_id": doc_id, "text": text, "unmasked_aadhaar_found": unmasked}, ensure_ascii=False)


@mcp.tool(description="Get a loan product (PL, BL or GL) and its list of required document types.")
def product_get(product_code: str) -> str:
    with connect() as con:
        r = con.execute("SELECT product_code, required_docs FROM products WHERE product_code=?", (product_code,)).fetchone()
    if not r:
        return json.dumps({"product_code": product_code, "error": "unknown product"})
    return json.dumps({"product_code": r["product_code"], "required_docs": split_csv(r["required_docs"])})


if __name__ == "__main__":
    mcp.run("stdio")
