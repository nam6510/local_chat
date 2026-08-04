"# local_chat" 

local_chat/
├── backend/                 # ------------------ ส่วนประมวลผลหลัก ------------------
│   ├── data/                # เก็บไฟล์เอกสารและ Vector DB
│   ├── models/              # เก็บไฟล์ LLM (.gguf) และ Embedding Models
│   ├── src/                 # โค้ด Backend หลัก
│   │   ├── __init__.py
│   │   ├── api.py           # สร้าง FastAPI Endpoints
│   │   ├── config.py
│   │   ├── llm_engine.py
│   │   ├── mcp_tools.py
│   │   └── rag_pipeline.py
│   ├── .env                 # ตัวแปรระบบฝั่ง Backend (Port ของ API, Path โมเดล)
│   ├── main_api.py          # Entry Point สำหรับรัน FastAPI (เช่น uvicorn main_api:app)
│   └── requirements.txt     # Library ฝั่ง Backend (llama-cpp-python, fastapi, chromadb)
│
├── frontend/                # ------------------ ส่วนแสดงผลและ UI ------------------
│   ├── assets/              # เก็บไฟล์รูปภาพ, โลโก้, CSS สำหรับตกแต่ง UI
│   ├── ui/                  
│   │   └── chat_app.py      # โค้ดหน้าจอหลัก (Streamlit หรือ Gradio)
│   ├── .env                 # ตัวแปรระบบฝั่ง Frontend (เช่น BACKEND_API_URL=http://localhost:8000)
│   └── requirements.txt     # Library ฝั่ง Frontend (streamlit, requests)
│
├── scripts/                 # ---------- สคริปต์จัดการรวบยอดสำหรับ Windows ----------
│   ├── install_deps.bat     # สคริปต์ติดตั้ง Library ให้ทั้ง 2 ส่วน
│   └── start_system.bat     # สคริปต์สำหรับกดรันทั้ง Backend และ Frontend พร้อมกัน
│
├── .gitignore               # อิกนอร์ไฟล์รวมของทั้งโปรเจกต์
└── README.md                # คู่มือภาพรวม
