"""
Checks a running DevMind AI from upload to impact analysis.

Start the AI service and the Spring Boot backend, then run:
    python demo/check_demo.py

It uploads demo/shop-demo through Spring Boot, asks what depends on
calculateTotal(), and compares the answer with the known correct one.
Needs only the Python standard library.
"""

import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

BACKEND = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8080"
DEMO = Path(__file__).resolve().parent / "shop-demo"

DIRECT = {"CheckoutService.checkout", "InvoiceService.generateInvoice",
          "PriceCalculatorTest.addsTaxToTheSubtotal"}
INDIRECT = {"NotificationService.emailInvoice", "OrderController.placeOrder",
            "OrderController.resendInvoice"}


def call(path, data=None, content_type="application/json"):
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
    request = urllib.request.Request(BACKEND + path, data, {"Content-Type": content_type})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        stop(f"{path} returned {e.code}: {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        stop(f"Cannot reach {BACKEND} ({e.reason}). Is the backend running?")


def stop(message):
    print(f"[FAIL] {message}")
    sys.exit(1)


def check(ok, message):
    if not ok:
        stop(message)
    print(f"[PASS] {message}")


def upload():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(DEMO.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                z.write(path, path.relative_to(DEMO.parent).as_posix())
    body = (b'--devmind\r\nContent-Disposition: form-data; name="file"; filename="shop-demo.zip"\r\n'
            b"Content-Type: application/zip\r\n\r\n" + buffer.getvalue() + b"\r\n--devmind--\r\n")
    return call("/api/projects/upload", body, "multipart/form-data; boundary=devmind")["projectId"]


def main():
    check(call("/api/health")["status"] == "UP", "Spring Boot is running")
    project_id = upload()
    check(bool(project_id), "Demo project uploaded")

    print("       Indexing (the first time downloads the embedding model, up to a few minutes)...")
    deadline = time.time() + 600
    while True:
        project = next(p for p in call("/api/projects") if p["projectId"] == project_id)
        if project["status"] in {"READY", "FAILED"}:
            break
        if time.time() > deadline:
            stop(f"Indexing did not finish in 10 minutes (status: {project['status']})")
        time.sleep(2)
    if project["status"] == "FAILED":
        stop(f"Indexing failed: {project['errorMessage']}")
    print("[PASS] Dependency graph built")

    question = "What could be affected if I modify calculateTotal()?"
    result = call(f"/api/projects/{project_id}/impact", {"question": question})
    check(result["status"] == "ok", "calculateTotal() found")
    for relation, expected in (("direct", DIRECT), ("indirect", INDIRECT)):
        found = {a["qualified_name"] for a in result["affected"] if a["relation"] == relation}
        check(found == expected, f"{relation.capitalize()} dependents: {', '.join(sorted(found)) or 'none'}")
    check(result["summary"]["files"] == 5, f"Affected files: {result['summary']['files']}")
    check(bool(result["explanation"]), "Explanation written by "
          + ("the LLM" if result["explanation_source"] == "llm" else "fixed rules, no LLM answer was used"))
    if result["explanation_note"]:
        print(f"       Note: {result['explanation_note']}")

    chat = call(f"/api/projects/{project_id}/chat", {"question": question})
    check("CheckoutService" in chat["answer"] and bool(chat["sources"]), "Chat gives the same answer, with sources")

    print("\nEverything works. Open http://localhost:3000, choose Impact Analysis, and try it yourself.")


if __name__ == "__main__":
    main()
