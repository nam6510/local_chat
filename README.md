"# local_chat" 

# Local Chat (Offline RAG + MCP)

โปรเจกต์ chatbot แบบ local ทั้งหมด ไม่ต้องต่อเน็ต

## โครงสร้างโปรเจกต์
- backend/  : FastAPI + LLM + RAG + MCP tools
- frontend/ : Streamlit/Gradio UI
- scripts/  : ติดตั้งและรันระบบบน Windows

## เริ่มต้นใช้งาน
1. รัน scripts\install_deps.bat
2. วางไฟล์โมเดล .gguf ไว้ที่ backend\models\llm\
3. รัน scripts\verify_models.bat
4. รัน scripts\start_system.bat

local_chat/
├── backend/
│   ├── data/
│   │   ├── raw_documents/       # ไฟล์ต้นฉบับ (pdf, docx, txt)
│   │   ├── processed/           # chunk/text ที่แปลงแล้ว
│   │   └── vector_db/           # chromadb persist directory
│   ├── models/
│   │   ├── llm/                 # ไฟล์ .gguf
│   │   ├── embeddings/
│   │   └── manifest.json        # checksum + license ของแต่ละโมเดล
│   ├── src/
│   │   ├── __init__.py
│   │   ├── api.py
│   │   ├── config.py
│   │   ├── llm_engine.py
│   │   ├── mcp/
│   │   │   ├── __init__.py
│   │   │   ├── db_tool.py
│   │   │   └── registry.py      # ลงทะเบียน MCP tools ทั้งหมด
│   │   └── rag_pipeline.py
│   ├── logs/
│   ├── tests/
│   ├── .env
│   ├── main_api.py
│   └── requirements.txt
│
├── frontend/
│   ├── assets/
│   ├── ui/
│   │   └── chat_app.py
│   ├── .env
│   └── requirements.txt
│
├── scripts/
│   ├── install_deps.bat
│   ├── start_system.bat
│   ├── check_health.bat         # เช็ค port/process ก่อนรัน (กันชนกันเวลา restart)
│   └── verify_models.bat        # เช็ค checksum โมเดลก่อนใช้งานจริง
│
├── .gitignore                   # อย่าลืม data/, models/, venv/, *.env
└── README.md