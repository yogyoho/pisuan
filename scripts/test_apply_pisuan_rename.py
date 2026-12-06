"""scripts/apply_pisuan_rename.py 的单元测试。

运行（仓库根执行）: python -m unittest scripts.test_apply_pisuan_rename -v
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

# 直跑本文件（python scripts/test_...py）时 sys.path[0] 是 scripts/，补仓库根使 scripts 包可导入
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.apply_pisuan_rename import DOC_KEEP_MARKER, rewrite_text

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "apply_pisuan_rename.py"


class RewriteTextTest(unittest.TestCase):
    """纯函数测试: 替换规则本体。"""

    def test_structural_renames(self):
        text, n = rewrite_text("from yuxi.storage import db\nimport yuxi.models\nYUXI_API_PORT = 1\n")
        self.assertEqual(
            text, "from pisuan.storage import db\nimport pisuan.models\nPISUAN_API_PORT = 1\n"
        )
        self.assertEqual(n, 3)

    def test_quoted_env_prefix_token(self):
        """引号内环境前缀 token（startswith 列表等）: 前瞻到引号边界也要改写。

        0.8 重 derive 时发现的真实漏改：test_resource_boundaries.py 的
        startswith(("CUBE_", "YUXI_", ...)) —— YUXI_ 后跟引号时旧前瞻失效，
        改名后测试剥离环境变量的意图落空。
        """
        text, _ = rewrite_text('env = {k: v for k, v in os.environ.items() if not k.startswith(("CUBE_", "YUXI_", "SANDBOX_"))}\n')
        self.assertIn('startswith(("CUBE_", "PISUAN_", "SANDBOX_"))', text)

    def test_bare_and_brand(self):
        text, _ = rewrite_text('X = "yuxi"\n# Yuxi 是一个知识库平台\n')
        self.assertEqual(text, 'X = "pisuan"\n# Pisuan 是一个知识库平台\n')

    def test_url_and_data_path(self):
        text, _ = rewrite_text("const u = new URL(url, 'http://yuxi.local')\nv: ./docker/volumes/yuxi\n")
        self.assertEqual(
            text, "const u = new URL(url, 'http://pisuan.local')\nv: ./docker/volumes/pisuan\n"
        )

    def test_protected_line(self):
        """含上游指称的行: 裸词不动，结构化标识符照改。"""
        text, _ = rewrite_text(
            "fork 自 xerrors/Yuxi，同步上游 Yuxi 项目\n路径: backend/package/yuxi/config\n"
        )
        self.assertEqual(
            text, "fork 自 xerrors/Yuxi，同步上游 Yuxi 项目\n路径: backend/package/pisuan/config\n"
        )

    def test_embedded_identifiers(self):
        text, _ = rewrite_text(
            "class YuxiWorker: ...\nx-yuxi-uid\n.yuxi/tmp\n_message_chunk_yuxi_events\n"
        )
        self.assertEqual(
            text,
            "class PisuanWorker: ...\nx-pisuan-uid\n.pisuan/tmp\n_message_chunk_pisuan_events\n",
        )

    def test_idempotent(self):
        once, _ = rewrite_text("from yuxi.a import b  # yuxi\nsee http://yuxi.local/api\n")
        twice, n = rewrite_text(once)
        self.assertEqual(once, twice)
        self.assertEqual(n, 0)


class EndToEndTest(unittest.TestCase):
    """临时 git 仓库端到端: 目录 mv + 内容重写 + 幂等。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.root = root
        (root / "backend/package/yuxi").mkdir(parents=True)
        (root / "packages/yuxi-cli").mkdir(parents=True)
        (root / "docs/superpowers/specs").mkdir(parents=True)
        (root / "backend/package/yuxi/core.py").write_text(
            "from yuxi.storage import db\n# 上游 Yuxi 项目\n", encoding="utf-8", newline=""
        )
        (root / "packages/yuxi-cli/main.py").write_text(
            "YUXI_API_PORT = 1\n", encoding="utf-8", newline=""
        )
        (root / "docs/guide.md").write_text(
            "fork 自 xerrors/Yuxi\n见 backend/package/yuxi/README\n", encoding="utf-8", newline=""
        )
        (root / "docs/superpowers/specs/design.md").write_text(
            "yuxi 保持原貌\n", encoding="utf-8", newline=""
        )
        (root / "backend/uv.lock").write_text('name = "yuxi"\n', encoding="utf-8", newline="")
        (root / "packages/yuxi-cli/src/yuxi_cli").mkdir(parents=True)
        (root / "packages/yuxi-cli/src/yuxi_cli/main.py").write_text(
            "from yuxi_cli.util import x\n", encoding="utf-8", newline=""
        )
        (root / "docs/public").mkdir(parents=True)
        (root / "docs/public/yuxi-icon.svg").write_text("<svg/>\n", encoding="utf-8", newline="")
        (root / "docs/yuxi-lockup-on-light.svg").write_text("<svg/>\n", encoding="utf-8", newline="")
        (root / "pkgs/yuxi_tool_yuxi").mkdir(parents=True)
        (root / "pkgs/yuxi_tool_yuxi/x.py").write_text("x = 1\n", encoding="utf-8", newline="")
        (root / "scripts").mkdir()
        for name in ("apply_pisuan_rename.py", "test_apply_pisuan_rename.py"):
            shutil.copy2(REPO_ROOT / "scripts" / name, root / "scripts" / name)
        for args in (
            ["init", "-q"],
            ["add", "-A"],
            ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        ):
            subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *extra: str) -> str:
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), *extra],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},  # Windows 管道默认 locale 编码, 强制子进程 UTF-8
            check=True,
        )
        return r.stdout

    def test_apply_renames_and_idempotent(self):
        # dry-run: 零改动
        dry = self._run()
        self.assertIn("目录 mv 实际执行: 0", dry)
        self.assertIn("当前含 yuxi 位置", dry)
        self.assertIn("跳过非 UTF-8 文件: 0", dry)
        # dry-run 须展示嵌套闭包的完整计划与文件改名计划
        self.assertIn("packages/yuxi-cli/src/yuxi_cli -> packages/pisuan-cli/src/pisuan_cli", dry)
        self.assertIn("pkgs/yuxi_tool_yuxi -> pkgs/pisuan_tool_pisuan", dry)
        self.assertIn("文件改名计划: 2", dry)
        self.assertIn("文件改名实际执行: 0", dry)
        for rel, expected in (
            ("backend/package/yuxi/core.py", "from yuxi.storage import db\n# 上游 Yuxi 项目\n"),
            ("backend/uv.lock", 'name = "yuxi"\n'),
            ("docs/guide.md", "fork 自 xerrors/Yuxi\n见 backend/package/yuxi/README\n"),
        ):
            self.assertEqual((self.root / rel).read_bytes(), expected.encode("utf-8"))
        out = self._run("--apply")
        self.assertIn("backend/package/yuxi -> backend/package/pisuan", out)
        self.assertIn("packages/yuxi-cli -> packages/pisuan-cli", out)
        self.assertEqual(
            (self.root / "backend/package/pisuan/core.py").read_text(encoding="utf-8"),
            "from pisuan.storage import db\n# 上游 Yuxi 项目\n",
        )
        self.assertEqual(
            (self.root / "backend/uv.lock").read_text(encoding="utf-8"),
            'name = "yuxi"\n',  # uv.lock 由 uv lock 重新生成, 脚本跳过
        )
        self.assertIn(
            "yuxi 保持原貌",
            (self.root / "docs/superpowers/specs/design.md").read_text(encoding="utf-8"),
        )
        # 嵌套目录两级都改名 + 文件基名改名
        self.assertIn("packages/yuxi-cli/src/yuxi_cli -> packages/pisuan-cli/src/pisuan_cli", out)
        self.assertIn("docs/public/yuxi-icon.svg -> docs/public/pisuan-icon.svg", out)
        self.assertIn("docs/yuxi-lockup-on-light.svg -> docs/pisuan-lockup-on-light.svg", out)
        self.assertEqual(
            (self.root / "packages/pisuan-cli/src/pisuan_cli/main.py").read_text(encoding="utf-8"),
            "from pisuan_cli.util import x\n",
        )
        self.assertTrue((self.root / "docs/public/pisuan-icon.svg").exists())
        self.assertIn("pkgs/yuxi_tool_yuxi -> pkgs/pisuan_tool_pisuan", out)
        self.assertTrue((self.root / "pkgs/pisuan_tool_pisuan/x.py").exists())
        # 幂等: 复跑无任何新变化（首次 apply 后工作树必然是脏的, 需显式放行）
        out2 = self._run("--apply", "--allow-dirty")
        self.assertIn("目录 mv 实际执行: 0", out2)
        self.assertIn("文件改名实际执行: 0", out2)
        self.assertIn("内容改写文件: 0", out2)

    def test_tool_files_excluded_from_rewrite(self):
        """改名工具与其测试被复制进仓库后, --apply 不得改写它们（否则自毁规则/断言）。"""
        self._run("--apply")
        for name in ("apply_pisuan_rename.py", "test_apply_pisuan_rename.py"):
            self.assertEqual(
                (self.root / "scripts" / name).read_bytes(),
                (REPO_ROOT / "scripts" / name).read_bytes(),
            )

    def test_dirty_worktree_guard(self):
        """--apply 遇未提交改动拒绝执行; --allow-dirty 显式放行。"""
        core = self.root / "backend/package/yuxi/core.py"
        core.write_text("from yuxi.storage import db\n# 上游 Yuxi 项目\ndirty = True\n", encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), "--apply"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.assertEqual(r.returncode, 1)
        self.assertIn("拒绝", r.stderr)
        self.assertTrue((self.root / "backend/package/yuxi").exists())
        self.assertEqual(
            core.read_text(encoding="utf-8"),
            "from yuxi.storage import db\n# 上游 Yuxi 项目\ndirty = True\n",
        )
        out = self._run("--apply", "--allow-dirty")
        self.assertIn("backend/package/yuxi -> backend/package/pisuan", out)
        self.assertTrue((self.root / "backend/package/pisuan/core.py").exists())


class DirtyDstTest(unittest.TestCase):
    """bug-272: dst 被 ignored 残留占据时不得静默跳过 mv。

    三分支裁决: tracked 占据 → raise; 全 ignored/untracked → scoped
    `git clean -fdX` 后 mv; 仍被非 ignored 未跟踪文件占据 → raise 带可行动路径。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.root = root
        (root / "backend/package/yuxi").mkdir(parents=True)
        (root / "backend/package/yuxi/core.py").write_text(
            "from yuxi.storage import db\n", encoding="utf-8", newline=""
        )
        (root / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8", newline="")
        for args in (
            ["init", "-q"],
            ["add", "-A"],
            ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        ):
            subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), *extra],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

    def test_apply_clears_ignored_dst_occupation(self):
        """dst 只有 ignored 残留(pycache) → scoped clean 后完成完整 mv。"""
        pycache = self.root / "backend/package/pisuan/__pycache__"
        pycache.mkdir(parents=True)
        (pycache / "core.cpython-313.pyc").write_bytes(b"\x00junk")
        r = self._run("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("backend/package/yuxi -> backend/package/pisuan", r.stdout)
        self.assertFalse((self.root / "backend/package/yuxi").exists())
        self.assertFalse(pycache.exists())  # ignored 占据被清除, 不混入改名结果
        self.assertEqual(
            (self.root / "backend/package/pisuan/core.py").read_text(encoding="utf-8"),
            "from pisuan.storage import db\n",
        )

    def test_apply_raises_on_untracked_dst_occupation(self):
        """dst 有非 ignored 未跟踪文件占据 → raise 且 exit≠0, 不做半改。"""
        occupy = self.root / "backend/package/pisuan/manual.txt"
        occupy.parent.mkdir(parents=True)
        occupy.write_text("hands off\n", encoding="utf-8", newline="")
        r = self._run("--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("backend/package/pisuan", r.stderr)
        self.assertIn("manual.txt", r.stderr)  # 可行动信息: 指出占据文件
        self.assertTrue((self.root / "backend/package/yuxi").exists())  # 未做 mv
        self.assertEqual(
            (self.root / "backend/package/yuxi/core.py").read_text(encoding="utf-8"),
            "from yuxi.storage import db\n",
        )

    @unittest.skipIf(os.name != "nt", "Windows 目录句柄阻止 rename 的语义")
    def test_apply_retries_mv_on_transient_lock(self):
        """git mv 遇 Windows 瞬时锁(Permission denied) → 有界重试后成功 (bug-272 重演实测)。"""
        lock = open(self.root / "backend/package/yuxi/core.py", "rb")  # 句柄阻止父目录 rename
        threading.Timer(0.5, lock.close).start()  # 0.5s 后释放, 落在重试窗口内
        r = self._run("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("backend/package/yuxi -> backend/package/pisuan", r.stdout)
        self.assertEqual(
            (self.root / "backend/package/pisuan/core.py").read_text(encoding="utf-8"),
            "from pisuan.storage import db\n",
        )


class ResidueAllowlistTest(unittest.TestCase):
    """12 项保留清单机检（2026-09-26 审计口径，详见 upstream-sync-guide 残余报告一节）。

    这些行在机械改名后的 localized 树中作为残余 yuxi 存活：无保护词且任何规则
    不命中。防两向漂移——规则误伤存活 token（行为断言）、清单与真实树脱节（存在断言）。
    """

    # (相对路径, 文件内存活 token, 改名后整行——rewrite_text 必须原样放行)
    # 0.8 口径（2026-12-07 重 derive）：seed_initial_users.py 已随上游移除（init 走
    # /api/auth/initialize）；web/ 面板的 promo=YUXI 链接未随 B7 重放（如需恢复属语义定制）。
    ALLOWLIST = [
        ("backend/test/integration/services/test_live_api_cleanup_run_rows.py", "YUXI-TEST-ordinary",
         'idempotency_key=f"YUXI-TEST-ordinary-{uuid.uuid4()}",'),
        ("docs/.vitepress/config.mts", "base: '/Yuxi/'",
         "base: '/Yuxi/',"),
        ("docs/.vitepress/config.mts", "href: '/Yuxi/favicon.svg'",
         "['link', { rel: 'icon', href: '/Yuxi/favicon.svg' }],"),
        ("docs/.vitepress/config.mts", "href: '/Yuxi/favicon.ico'",
         "['link', { rel: 'alternate icon', href: '/Yuxi/favicon.ico' }],"),
        ("docs/develop-guides/contributing.md", "Yuxi.git",
         "git clone https://github.com/<your-username>/Yuxi.git"),
        ("docs/develop-guides/parallel-worktree-environments.md", "Yuxi-prod",
         "| `Yuxi-prod` | 独立生产环境，不参与开发 | 生产专用目录 |"),
        ("docs/develop-guides/parallel-worktree-environments.md", "Yuxi-feature-a",
         "git worktree add ../Yuxi-feature-a -b feat/example upstream/main"),
        ("docs/develop-guides/parallel-worktree-environments.md", "cd ../Yuxi-feature-a",
         "cd ../Yuxi-feature-a"),
        ("docs/develop-guides/parallel-worktree-environments.md", "cp ../Yuxi/.env",
         "cp ../Yuxi/.env .env"),
    ]

    def test_allowlist_entries_exist_in_tree(self):
        """清单与真实树不脱节：每条目的文件与存活 token 仍在源语义树中。"""
        for i, (rel, token, _) in enumerate(self.ALLOWLIST):
            with self.subTest(entry=f"{i}: {rel}::{token}"):
                text = (REPO_ROOT / rel).read_text(encoding="utf-8")
                self.assertIn(token, text)

    def test_allowlist_lines_rewrite_invariant(self):
        """规则不误伤：任何规则演化都不得改写保留行（否则 localized 残余口径漂移）。"""
        for i, (rel, token, line) in enumerate(self.ALLOWLIST):
            with self.subTest(entry=f"{i}: {rel}::{token}"):
                new, _ = rewrite_text(line)
                self.assertEqual(new, line)


class ProtectedDocLinesTest(unittest.TestCase):
    """文档自描述行哨兵机检：行内嵌 <!-- rename-keep --> 的行必须被 rewrite_text 原样放行。

    0.8 源树暂无携带哨兵行的文档（CLAUDE.md / upstream-sync-guide.md 属 Phase 7 收尾
    重建，届时应恢复树扫描 + 数量下限版），此处用带 yuxi 字样的真实形态合成行锁定
    机制本身：哨兵行含 yuxi 也必须逐字存活——这正是哨兵存在的意义。
    """

    MARKER_LINES = (
        "- **`pisuan-localized`** → pisuan-custom 顶端 + 脚本生成的机械改名层（yuxi→pisuan），可随时重建 <!-- rename-keep -->\n",
        "工作目录：C:\\workspace\\pisuan（语义树）/ pisuan-localized（改名衍生物，含 yuxi 旧名自述） <!-- rename-keep -->\n",
    )

    def test_marked_doc_lines_rewrite_invariant(self):
        for line in self.MARKER_LINES:
            with self.subTest(line=line.strip()[:60]):
                new, _ = rewrite_text(line)
                self.assertEqual(new, line, "哨兵行必须逐字存活（含 yuxi 也不得改写）")


if __name__ == "__main__":
    unittest.main()
