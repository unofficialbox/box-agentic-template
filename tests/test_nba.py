"""Next Best Action starter: one flow per recommendation, match rule as data."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_nba  # noqa: E402


def project_copy(tmp):
    root = Path(tmp) / "p"
    shutil.copytree(ROOT / "config", root / "config")
    return root


def edit(root, change):
    path = root / "config/salesforce/nba.json"
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))
    return data


class NextBestActionTests(unittest.TestCase):
    def test_reference_template_leaves_nba_off(self):
        data = json.loads((ROOT / "config/salesforce/nba.json").read_text())
        self.assertFalse(data["enabled"])
        self.assertEqual(build_nba.render(ROOT), {})
        result = subprocess.run(
            [sys.executable, "scripts/build_nba.py", "--check"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("off", result.stdout)

    def test_enabled_strategy_uses_config_data_and_one_flow_each(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project_copy(tmp)
            edit(root, lambda data: data.update(
                enabled=True,
                recommendations=data["recommendations"][:1] + [{
                    **data["recommendations"][1],
                    "match_formula": 'ISPICKVAL($Record.StageName, "Discover")',
                }],
            ))
            files = build_nba.render(root)
            flows = [path for path in files if path.startswith("salesforce-project/force-app/main/default/flows/")]
            self.assertEqual(len(flows), 2)
            strategy = files["salesforce-project/force-app/main/default/recommendationStrategies/Sample_Recommendations.recommendationStrategy-meta.xml"]
            self.assertIn("<object>Recommendation</object>", strategy)
            self.assertIn("<contextRecordType>Opportunity</contextRecordType>", strategy)
            page = files["salesforce-project/force-app/main/default/flexipages/Sample_Recommendations.flexipage-meta.xml"]
            self.assertIn("runtime_communities_nba:builderNbaWidget", page)
            for flow in flows:
                start = re.search(r"<start>.*?</start>", files[flow], re.S).group(0)
                self.assertIn("<connector>", start)
                self.assertIn("<isInput>true</isInput>", files[flow])
                self.assertIn("<name>recordId</name>", files[flow])
                self.assertIn("<status>Active</status>", files[flow])
            payload = json.loads(files["salesforce-project/nba/Sample_Recommendations.recommendations.json"])
            self.assertEqual(payload["connectApi"]["method"], "POST")
            self.assertEqual(payload["connectApi"]["getReturns"], "METHOD_NOT_ALLOWED")
            self.assertEqual(payload["connectApi"]["itemName"], "target.name")
            self.assertEqual(
                [item["ActionReference"] for item in payload["recommendations"]],
                ["Sample_Renewal_Brief", "Sample_Renewal_Terms"],
            )
            self.assertEqual(payload["recommendations"][0]["matchFormula"], 'CONTAINS($Record.Description, "brief")')
            self.assertEqual(payload["recommendations"][1]["matchFormula"], 'ISPICKVAL($Record.StageName, "Discover")')
            self.assertEqual(payload["recommendations"][0]["AcceptanceLabel"], "Open")
            self.assertEqual(payload["recommendations"][0]["RejectionLabel"], "Dismiss")
            self.assertEqual(build_nba.build(root), [
                "salesforce-project/force-app/main/default/recommendationStrategies/Sample_Recommendations.recommendationStrategy-meta.xml",
                "salesforce-project/force-app/main/default/flexipages/Sample_Recommendations.flexipage-meta.xml",
                "salesforce-project/nba/Sample_Recommendations.recommendations.json",
                *flows,
            ])
            self.assertEqual(build_nba.build(root, check=True), [])
            written = root / flows[0]
            written.write_text(written.read_text() + "\n")
            self.assertEqual(build_nba.build(root, check=True), [flows[0]])

    def test_rejects_picklist_equals_and_unsafe_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project_copy(tmp)
            original = (root / "config/salesforce/nba.json").read_text()

            def restore(change):
                (root / "config/salesforce/nba.json").write_text(original)
                edit(root, change)

            restore(lambda data: data["recommendations"][0].update(match_formula='$Record.StageName = "Discover"'))
            with self.assertRaisesRegex(ValueError, "ISPICKVAL"):
                build_nba.render(root)
            cases = [
                lambda data: data.update(enabled="yes"),
                lambda data: data.update(enabled=True, developer_name="1bad"),
                lambda data: data.update(enabled=True, context_object="Bad Name"),
                lambda data: data.update(enabled=True, max_results=0),
                lambda data: data.update(enabled=True, recommendations=[]),
                lambda data: data["recommendations"].append(dict(data["recommendations"][0])),
                lambda data: data["recommendations"][0].update(match_formula="has a login_token"),
                lambda data: data["recommendations"][0].update(acceptance_label=""),
                lambda data: data["recommendations"][0].update(match_formula='$Record.StageName != "Discover"'),
                lambda data: data.update(recommendations=["nope"]),
            ]
            for change in cases:
                restore(change)
                with self.assertRaises(ValueError):
                    build_nba.render(root)

    def test_refuses_symlink_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project_copy(tmp)
            edit(root, lambda data: data.update(enabled=True))
            outside = Path(tmp) / "elsewhere"
            outside.mkdir()
            (root / "salesforce-project").symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "symlink"):
                build_nba.build(root)

    def test_skills_and_docs_keep_the_starter_constraints(self):
        create = (ROOT / ".agents/skills/create-use-case/SKILL.md").read_text()
        connect = (ROOT / ".agents/skills/connect-tools/SKILL.md").read_text()
        surfaces = (ROOT / "docs/SALESFORCE-SURFACES.md").read_text()
        box = (ROOT / "docs/BOX-SALESFORCE.md").read_text()
        self.assertIn("build_nba.py", create)
        self.assertIn("runtime_communities_nba:builderNbaWidget", create)
        self.assertIn("ISPICKVAL", create)
        self.assertIn("recordId", create)
        self.assertIn("createCollaboration", connect)
        self.assertIn("Sample Renewal", connect)
        self.assertIn("showParentPath", connect)
        self.assertIn("<object>Recommendation</object>", surfaces)
        self.assertIn("METHOD_NOT_ALLOWED", surfaces)
        self.assertIn("target.name", surfaces)
        self.assertIn("nothing is connected to the Start element", surfaces)
        self.assertIn("Sample Renewal", box)
        self.assertIn("showParentPath", box)
        source = (ROOT / "scripts/build_nba.py").read_text()
        self.assertNotIn("Prologis", source)
        self.assertNotIn("racking", source)
