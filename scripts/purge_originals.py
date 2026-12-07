"""원본 사진·PDF 정리. 기본은 미리보기(아무것도 지우지 않음), --apply를 붙이면 실제로 지운다.
사용: PYTHONPATH=. python scripts/purge_originals.py [--apply]
"""
import asyncio
import sys

from dotenv import load_dotenv

load_dotenv()

from tortoise import Tortoise  # noqa: E402

from app.core.db.databases import TORTOISE_ORM  # noqa: E402
from app.services import purge  # noqa: E402


async def main() -> None:
    apply = "--apply" in sys.argv
    await Tortoise.init(config=TORTOISE_ORM)
    try:
        print(await purge.purge_expired(apply=apply))
    finally:
        await Tortoise.close_connections()


asyncio.run(main())
