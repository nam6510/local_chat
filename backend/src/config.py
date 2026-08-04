"""
config.py
---------
ศูนย์กลาง config ของ backend ทั้งหมด
- โหลดค่าจาก .env
- กำหนด path ทั้งหมดแบบ absolute (อิงจากตำแหน่งไฟล์นี้ ไม่ใช่ current working directory)
  เพื่อให้รันจากที่ไหนก็ได้ผลลัพธ์เหมือนกัน (สำคัญมากตอนรันเป็น Windows Service)
- มีฟังก์ชัน validate_config() ให้เรียกตอน startup เพื่อเช็คว่าทุกอย่างพร้อมก่อนรันจริง
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
import sys
import logging
from pathlib import Path
from dotenv import load_dotenv

# ============================================================
# Path หลักของโปรเจกต์
# ============================================================
# ไฟล์นี้อยู่ที่ backend/src/config.py -> backend/ คือ parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"

# โหลด .env (ถ้าไม่เจอไฟล์ก็ไม่ error แต่จะใช้ default ด้านล่างแทน)
load_dotenv(dotenv_path=ENV_PATH)


def _get_env(key: str, default: str) -> str:
    """ดึงค่าจาก environment variable พร้อม default"""
    return os.getenv(key, default)


def _get_env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except ValueError:
        return default


def _get_env_bool(key: str, default: bool) -> bool:
    val = os.getenv(key, str(default)).strip().lower()
    return val in ("1", "true", "yes", "on")


# ============================================================
# Data paths
# ============================================================
DATA_DIR = BACKEND_DIR / "data"
RAW_DOCUMENTS_DIR = DATA_DIR / "raw_documents"
PROCESSED_DIR = DATA_DIR / "processed"
VECTOR_DB_DIR = DATA_DIR / "vector_db"

# ============================================================
# Model paths
# ============================================================
MODELS_DIR = BACKEND_DIR / "models"
LLM_MODELS_DIR = MODELS_DIR / "llm"
EMBEDDING_MODELS_DIR = MODELS_DIR / "embeddings"
MODELS_MANIFEST_PATH = MODELS_DIR / "manifest.json"

# ชื่อไฟล์โมเดลที่จะใช้จริง (ระบุใน .env เพราะอาจเปลี่ยนได้ตามเครื่อง)
LLM_MODEL_FILENAME = _get_env("LLM_MODEL_FILENAME", "")
EMBEDDING_MODEL_FILENAME = _get_env("EMBEDDING_MODEL_FILENAME", "")

LLM_MODEL_PATH = LLM_MODELS_DIR / LLM_MODEL_FILENAME if LLM_MODEL_FILENAME else None
EMBEDDING_MODEL_PATH = (
    EMBEDDING_MODELS_DIR / EMBEDDING_MODEL_FILENAME if EMBEDDING_MODEL_FILENAME else None
)

# ============================================================
# Logs
# ============================================================
LOGS_DIR = BACKEND_DIR / "logs"
LOG_FILE_PATH = LOGS_DIR / "backend.log"
LOG_LEVEL = _get_env("LOG_LEVEL", "INFO").upper()

# ============================================================
# API server config
# ============================================================
API_HOST = _get_env("API_HOST", "127.0.0.1")
API_PORT = _get_env_int("API_PORT", 8000)

# ============================================================
# LLM engine config
# ============================================================
LLM_CONTEXT_SIZE = _get_env_int("LLM_CONTEXT_SIZE", 4096)
LLM_N_THREADS = _get_env_int("LLM_N_THREADS", os.cpu_count() or 4)
LLM_N_GPU_LAYERS = _get_env_int("LLM_N_GPU_LAYERS", 0)  # 0 = CPU only (server ส่วนใหญ่ไม่มี GPU)
LLM_MAX_TOKENS = _get_env_int("LLM_MAX_TOKENS", 512)
LLM_TEMPERATURE = float(_get_env("LLM_TEMPERATURE", "0.7"))

# จำกัดจำนวน request พร้อมกัน กัน CPU ล้นตอนมีคนใช้พร้อมกันหลายคน
MAX_CONCURRENT_REQUESTS = _get_env_int("MAX_CONCURRENT_REQUESTS", 2)

# ============================================================
# RAG config
# ============================================================
RAG_CHUNK_SIZE = _get_env_int("RAG_CHUNK_SIZE", 500)
RAG_CHUNK_OVERLAP = _get_env_int("RAG_CHUNK_OVERLAP", 50)
RAG_TOP_K = _get_env_int("RAG_TOP_K", 4)
CHROMA_COLLECTION_NAME = _get_env("CHROMA_COLLECTION_NAME", "local_chat_docs")

# ============================================================
# MCP / Database config
# ============================================================
# ตัวอย่าง: SQLite path หรือ connection string ของ DB ที่ MCP tool จะต่อ
MCP_DB_PATH = _get_env("MCP_DB_PATH", str(DATA_DIR / "app_db" / "app.db"))
MCP_ENABLED = _get_env_bool("MCP_ENABLED", True)

# ============================================================
# Logging setup
# ============================================================
def setup_logging() -> logging.Logger:
    """ตั้งค่า logging ให้เขียนทั้งลง console และไฟล์ใน logs/"""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("local_chat")
    logger.setLevel(LOG_LEVEL)
    logger.handlers.clear()  # กัน handler ซ้ำเวลา reload

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    # File handler
    file_handler = logging.FileHandler(LOG_FILE_PATH, encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    return logger


logger = setup_logging()


# ============================================================
# Validation - เรียกตอน startup เพื่อเช็คว่าทุกอย่างพร้อมก่อนรันจริง
# ============================================================
class ConfigError(Exception):
    """เกิด error ตอน validate config ก่อน server เริ่มรัน"""
    pass


def validate_config(strict: bool = True) -> list[str]:
    """
    เช็คความพร้อมของระบบก่อนรันจริง คืนค่าเป็น list ของ warning/error message
    ถ้า strict=True และเจอ error ร้ายแรง จะ raise ConfigError ทันที
    (ใช้ตอน startup ของ main_api.py)
    """
    errors: list[str] = []
    warnings: list[str] = []

    # 1) เช็คโฟลเดอร์หลักที่จำเป็น สร้างให้อัตโนมัติถ้ายังไม่มี
    required_dirs = [
        DATA_DIR, RAW_DOCUMENTS_DIR, PROCESSED_DIR, VECTOR_DB_DIR,
        MODELS_DIR, LLM_MODELS_DIR, EMBEDDING_MODELS_DIR, LOGS_DIR,
    ]
    for d in required_dirs:
        if not d.exists():
            logger.warning(f"Directory not found, creating: {d}")
            d.mkdir(parents=True, exist_ok=True)

    # 2) เช็คไฟล์โมเดล LLM
    if not LLM_MODEL_FILENAME:
        errors.append("LLM_MODEL_FILENAME ไม่ได้ถูกกำหนดใน .env")
    elif LLM_MODEL_PATH is None or not LLM_MODEL_PATH.exists():
        errors.append(f"ไม่พบไฟล์โมเดล LLM ที่: {LLM_MODEL_PATH}")

    # 3) เช็คไฟล์ embedding model
    if not EMBEDDING_MODEL_FILENAME:
        warnings.append("EMBEDDING_MODEL_FILENAME ไม่ได้ถูกกำหนดใน .env (RAG จะใช้งานไม่ได้)")
    elif EMBEDDING_MODEL_PATH is None or not EMBEDDING_MODEL_PATH.exists():
        errors.append(f"ไม่พบไฟล์ embedding model ที่: {EMBEDDING_MODEL_PATH}")

    # 4) เช็คว่า vector_db เขียนได้ (permission)
    try:
        test_file = VECTOR_DB_DIR / ".write_test"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink()
    except Exception as e:
        errors.append(f"เขียนไฟล์ใน vector_db ไม่ได้ (permission?): {e}")

    # 5) เช็ค manifest.json มีอยู่ไหม (ไม่บังคับ แต่เตือน)
    if not MODELS_MANIFEST_PATH.exists():
        warnings.append(f"ไม่พบ manifest.json ที่ {MODELS_MANIFEST_PATH} (ข้าม checksum verification)")

    # 6) เช็ค MCP DB path ถ้าเปิดใช้งาน
    if MCP_ENABLED:
        mcp_db_dir = Path(MCP_DB_PATH).parent
        if not mcp_db_dir.exists():
            logger.warning(f"MCP DB directory not found, creating: {mcp_db_dir}")
            mcp_db_dir.mkdir(parents=True, exist_ok=True)

    # Log ผลลัพธ์ทั้งหมด
    for w in warnings:
        logger.warning(w)
    for e in errors:
        logger.error(e)

    if errors and strict:
        raise ConfigError(
            "Config validation ล้มเหลว ({} errors) — ดูรายละเอียดใน log ({})".format(
                len(errors), LOG_FILE_PATH
            )
        )

    return warnings + errors


def print_config_summary() -> None:
    """แสดงสรุป config ปัจจุบัน ใช้ตอน debug หรือ startup"""
    logger.info("=" * 60)
    logger.info("Local Chat - Config Summary")
    logger.info("=" * 60)
    logger.info(f"BACKEND_DIR          : {BACKEND_DIR}")
    logger.info(f"API                  : http://{API_HOST}:{API_PORT}")
    logger.info(f"LLM_MODEL_PATH       : {LLM_MODEL_PATH}")
    logger.info(f"EMBEDDING_MODEL_PATH : {EMBEDDING_MODEL_PATH}")
    logger.info(f"VECTOR_DB_DIR        : {VECTOR_DB_DIR}")
    logger.info(f"LLM_CONTEXT_SIZE     : {LLM_CONTEXT_SIZE}")
    logger.info(f"LLM_N_THREADS        : {LLM_N_THREADS}")
    logger.info(f"LLM_N_GPU_LAYERS     : {LLM_N_GPU_LAYERS}")
    logger.info(f"MAX_CONCURRENT_REQ   : {MAX_CONCURRENT_REQUESTS}")
    logger.info(f"MCP_ENABLED          : {MCP_ENABLED}")
    logger.info("=" * 60)


if __name__ == "__main__":
    # รันไฟล์นี้ตรงๆ เพื่อทดสอบว่า config โหลดถูกต้องและ validate ผ่าน
    # ใช้คำสั่ง: python config.py
    try:
        issues = validate_config(strict=False)
        print_config_summary()
        if issues:
            print("\n⚠ พบปัญหา/คำเตือนดังนี้:")
            for i in issues:
                print(f"  - {i}")
        else:
            print("\n✓ Config พร้อมใช้งาน ไม่พบปัญหา")
    except ConfigError as e:
        print(f"\n✗ Config error: {e}")
        sys.exit(1)
