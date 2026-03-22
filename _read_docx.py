import sys
import os

try:
    import docx
except ImportError:
    print("python-docx not installed. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-docx"])
    import docx

doc_path = r"C:\Users\MTN\OneDrive\Desktop\MTN\External Projects\Tariro - Closed loop Adaptive learning cotrol system\Chapte 3 - Adaptive loop Control System (1).docx"
out_path = r"C:\Users\MTN\OneDrive\Desktop\MTN\External Projects\Tariro - Closed loop Adaptive learning cotrol system\_chapter3.txt"

try:
    doc = docx.Document(doc_path)
    text = '\n'.join([p.text for p in doc.paragraphs if p.text.strip()])
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    print("Successfully extracted text to " + out_path)
except Exception as e:
    print("Error reading document:", e)
