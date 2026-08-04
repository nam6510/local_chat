"""
llm_engine.py
-------------
ห่อการทำงานของ llama-cpp-python ให้ใช้งานง่ายและปลอดภัยสำหรับ production
- Lazy-load โมเดล (โหลดครั้งเดียว ใช้ซ้ำได้ทั้ง process)
- จำกัด concurrent request ด้วย semaphore (กัน CPU ล้นตาม MAX_CONCURRENT_REQUESTS ใน config)
- รองรับทั้งแบบ generate ปกติ และ streaming
- Error message ชัดเจนเวลาโหลดโมเดลไม่สำเร็จ (เช่น path ผิด, RAM ไม่พอ, ไฟล์เสีย)

หมายเหตุสำคัญสำหรับ deployment บน Windows offline:
llama-cpp-python ส่วนใหญ่ "ไม่มี prebuilt wheel" ให้ทุก Python version/OS
ถ้า pip install ธรรมดาแล้วมันไปโหลด .tar.gz มา compile เอง ต้องมี:
  - Visual Studio Build Tools (C++ build tools) ติดตั้งไว้บนเครื่องที่ build wheel
  - หรือหา prebuilt wheel ที่ตรง python version + CPU (avx2/avx512) มาก่อนแล้วโหลดแบบ offline
แนะนำให้ build wheel ล่วงหน้าบนเครื่องที่มีเน็ต แล้วเอา .whl มาใส่ wheelhouse/ สำหรับติดตั้ง offline
"""

from __future__ import annotations

import threading
import time
from typing import Iterator, Optional, List, Dict, Any

import config

logger = config.logger


class LLMEngineError(Exception):
    """Error ที่เกี่ยวกับการโหลดหรือเรียกใช้งาน LLM engine"""
    pass


class LLMEngine:
    """
    Singleton wrapper รอบ llama_cpp.Llama
    เรียกใช้ผ่าน get_engine() เท่านั้น อย่า instantiate ตรงๆ
    """

    _instance: Optional["LLMEngine"] = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._llm = None
        self._model_lock = threading.Lock()  # กัน generate ชนกันตอน initialize
        # semaphore จำกัดจำนวน request ที่ประมวลผลพร้อมกันจริง (ตาม config)
        self._semaphore = threading.Semaphore(config.MAX_CONCURRENT_REQUESTS)
        self._loaded = False

    # --------------------------------------------------------
    # Model loading
    # --------------------------------------------------------
    def load(self) -> None:
        """โหลดโมเดลเข้า memory ครั้งแรก (thread-safe, โหลดซ้ำจะข้าม)"""
        if self._loaded:
            return

        with self._model_lock:
            if self._loaded:  # เช็คซ้ำหลังได้ lock กัน race condition
                return

            if config.LLM_MODEL_PATH is None or not config.LLM_MODEL_PATH.exists():
                raise LLMEngineError(
                    f"ไม่พบไฟล์โมเดล LLM ที่ {config.LLM_MODEL_PATH}\n"
                    f"เช็คว่า: 1) วางไฟล์ .gguf ไว้ที่ backend/models/llm/ แล้ว "
                    f"2) LLM_MODEL_FILENAME ใน .env ตรงกับชื่อไฟล์จริง"
                )

            try:
                from llama_cpp import Llama
            except ImportError as e:
                raise LLMEngineError(
                    "ไม่พบ package llama-cpp-python — ติดตั้งไม่สำเร็จหรือยังไม่ได้ติดตั้ง\n"
                    "บน Windows offline: ต้อง build wheel ล่วงหน้าจากเครื่องที่มีเน็ต "
                    "(หรือใช้ prebuilt wheel ที่ตรง python version + CPU) แล้วติดตั้งผ่าน "
                    "wheelhouse ด้วย pip install --no-index --find-links=wheelhouse"
                ) from e

            logger.info(f"Loading LLM model: {config.LLM_MODEL_PATH} ...")
            t0 = time.time()
            try:
                self._llm = Llama(
                    model_path=str(config.LLM_MODEL_PATH),
                    n_ctx=config.LLM_CONTEXT_SIZE,
                    n_threads=config.LLM_N_THREADS,
                    n_gpu_layers=config.LLM_N_GPU_LAYERS,
                    verbose=False,
                )
            except Exception as e:
                raise LLMEngineError(
                    f"โหลดโมเดลไม่สำเร็จ: {e}\n"
                    f"สาเหตุที่เป็นไปได้: ไฟล์โมเดลเสีย/ไม่ครบ, RAM ไม่พอสำหรับ "
                    f"n_ctx={config.LLM_CONTEXT_SIZE}, หรือไฟล์ไม่ใช่ .gguf ที่ถูกต้อง"
                ) from e

            elapsed = time.time() - t0
            self._loaded = True
            logger.info(f"Model loaded successfully in {elapsed:.1f}s")

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    # --------------------------------------------------------
    # Generation (non-streaming)
    # --------------------------------------------------------
    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """
        ยิง prompt แบบ chat completion แล้วรอผลลัพธ์เต็มก่อนคืนค่า (ไม่ stream)
        คืนค่าเป็น string คำตอบล้วนๆ
        """
        if not self._loaded:
            self.load()

        messages = self._build_messages(prompt, system_prompt)

        # จำกัด concurrent request ตาม config — ถ้าเต็มจะรอคิว
        acquired = self._semaphore.acquire(timeout=120)
        if not acquired:
            raise LLMEngineError("ระบบมีคนใช้งานพร้อมกันเยอะเกินไป กรุณาลองใหม่อีกครั้ง (timeout รอคิว)")

        try:
            t0 = time.time()
            result = self._llm.create_chat_completion(
                messages=messages,
                max_tokens=max_tokens or config.LLM_MAX_TOKENS,
                temperature=temperature if temperature is not None else config.LLM_TEMPERATURE,
                stream=False,
            )
            elapsed = time.time() - t0
            text = result["choices"][0]["message"]["content"]
            logger.info(f"Generated {len(text)} chars in {elapsed:.2f}s")
            return text
        except Exception as e:
            logger.error(f"Generation failed: {e}")
            raise LLMEngineError(f"เกิดข้อผิดพลาดระหว่างสร้างคำตอบ: {e}") from e
        finally:
            self._semaphore.release()

    # --------------------------------------------------------
    # Generation (streaming) — ใช้กับ SSE/websocket ฝั่ง API ได้
    # --------------------------------------------------------
    def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Iterator[str]:
        """ยิง prompt แบบ stream คืนค่าเป็น generator ของ token/chunk ทีละส่วน"""
        if not self._loaded:
            self.load()

        messages = self._build_messages(prompt, system_prompt)

        acquired = self._semaphore.acquire(timeout=120)
        if not acquired:
            raise LLMEngineError("ระบบมีคนใช้งานพร้อมกันเยอะเกินไป กรุณาลองใหม่อีกครั้ง (timeout รอคิว)")

        try:
            stream = self._llm.create_chat_completion(
                messages=messages,
                max_tokens=max_tokens or config.LLM_MAX_TOKENS,
                temperature=temperature if temperature is not None else config.LLM_TEMPERATURE,
                stream=True,
            )
            for chunk in stream:
                delta = chunk["choices"][0]["delta"]
                if "content" in delta and delta["content"]:
                    yield delta["content"]
        except Exception as e:
            logger.error(f"Streaming generation failed: {e}")
            raise LLMEngineError(f"เกิดข้อผิดพลาดระหว่าง stream คำตอบ: {e}") from e
        finally:
            self._semaphore.release()

    # --------------------------------------------------------
    # Helpers
    # --------------------------------------------------------
    @staticmethod
    def _build_messages(prompt: str, system_prompt: Optional[str]) -> List[Dict[str, str]]:
        messages: List[Dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        return messages

    def unload(self) -> None:
        """คืน memory (ใช้ตอน shutdown หรือ reload โมเดลใหม่)"""
        with self._model_lock:
            self._llm = None
            self._loaded = False
            logger.info("Model unloaded")


# ============================================================
# Singleton accessor — ทุกที่ในโปรเจกต์ควรเรียกผ่านฟังก์ชันนี้
# ============================================================
def get_engine() -> LLMEngine:
    if LLMEngine._instance is None:
        with LLMEngine._instance_lock:
            if LLMEngine._instance is None:
                LLMEngine._instance = LLMEngine()
    return LLMEngine._instance


# ============================================================
# Self-test — รันไฟล์นี้ตรงๆ เพื่อทดสอบโหลดโมเดลจริงบนเครื่อง
# ใช้คำสั่ง: python llm_engine.py
# ============================================================
if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("LLM Engine - Self Test")
    print("=" * 60)

    try:
        engine = get_engine()
        engine.load()

        test_prompt = "สวัสดี ช่วยแนะนำตัวสั้นๆ หน่อย"
        print(f"\nPrompt: {test_prompt}")
        print("-" * 60)

        t0 = time.time()
        response = engine.generate(test_prompt)
        elapsed = time.time() - t0

        print(f"Response: {response}")
        print("-" * 60)
        print(f"Time taken: {elapsed:.2f}s")
        print("\n✓ Self-test ผ่าน — โมเดลทำงานได้ปกติ")

    except LLMEngineError as e:
        print(f"\n✗ LLM Engine Error:\n{e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        sys.exit(1)