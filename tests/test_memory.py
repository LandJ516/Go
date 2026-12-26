"""使用独立目录测试，避免读取或写入真实规则库。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1] / "skills/go-write/scripts/memory.py"


class GoTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="go-check-"))
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONUTF8="1")

    def call(self, *args, data=None, success=True):
        result = subprocess.run([sys.executable, "-B", SCRIPT, *args],
                                env=self.env, input=json.dumps(data, ensure_ascii=False),
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode == 0, success, result.stderr or result.stdout)
        if success:
            return json.loads(result.stdout)

    def sample(self, n, work, vote="+"):
        return dict(before=f"样例{n}的结果具有普遍意义。", after=f"样例{n}在测试条件下有效。",
                    work=work, observations=[dict(id="limit-claim", kind="论证", scope="结论",
                    rule="先限定结论适用的范围。", vote=vote, why="调整断言范围。", a=[1], b=[1])])

    def test_accumulate(self):
        self.assertEqual(self.call("show")["batches"], 0)
        for n, work, vote, status in [(1, "w001", "+", "候选"), (2, "w001", "+", "候选"),
                                      (3, "w002", "+", "稳定"), (4, "w003", "-", "待复核")]:
            event = self.sample(n, work, vote)
            if vote == "-":
                event["before"], event["after"] = event["after"], event["before"]
            result = self.call("learn", data=event)
            self.assertEqual(result["rules"]["limit-claim"]["status"], status)
            self.call("learn", data=event)
            self.assertEqual(self.call("show")["batches"], n)
        evidence = self.call("evidence")
        self.assertNotIn("样例", str(evidence))
        self.assertEqual(len(evidence), 4)

    def test_rejection(self):
        sample = self.sample(1, "w001")
        self.call("learn", data=sample)
        self.call("learn", data=dict(sample, before=sample["after"], after=sample["before"]), success=False)
        self.call("learn", data=dict(sample, work="w002", after="第三版"), success=False)
        invalid = self.sample(2, "w002")
        invalid["observations"][0]["b"] = [100]
        self.call("learn", data=invalid, success=False)
        copy = self.sample(3, "w003")
        copy["before"] = "这是一段不应该出现在永久记录中的长句子"
        copy["observations"][0]["why"] = copy["before"]
        self.call("learn", data=copy, success=False)
        self.assertEqual(self.call("show")["batches"], 1)

    def test_word(self):
        docx = self.home / "B.docx"
        with ZipFile(docx, "x") as archive:
            archive.writestr("word/document.xml", """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:r><w:t>条件</w:t></w:r>
            <w:del><w:r><w:delText>旧</w:delText></w:r></w:del>
            <w:ins><w:r><w:t>新</w:t></w:r></w:ins></w:p>
            <w:tbl><w:tr><w:tc><w:p><w:r><w:t>结果</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
            </w:body></w:document>""".encode())
        txt = self.home / "A.md"
        with txt.open("x", encoding="utf-8") as out:
            out.write("原文")
        self.assertEqual(self.call("inspect", txt, docx)["B"], {"1": "条件新", "2": "结果"})
        self.call("learn", txt, docx, data={k: v for k, v in self.sample(1, "w001").items()
                                            if k in ("work", "observations")})
        self.assertTrue(self.call("inspect", txt, docx)["duplicate"])
        self.assertNotIn(str(docx), str(self.call("evidence")))


if __name__ == "__main__":
    unittest.main()
