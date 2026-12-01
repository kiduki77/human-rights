import json
import subprocess
import sys
import unittest

from helpers import L0_AXES, L3_AXES, ONE, PLUGIN, Repo, install_example_plan, no_terminal
from runtime import autonomy
from runtime.approvals import gates
from runtime.config import set_section
from runtime.routing.router import route
from runtime.state.store import Workspace

LIMITS = "limits:\n  max_files: 40\n"


def hook(tool, **inp):
    proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "approval_guard.py")],
                          input=json.dumps({"tool_name": tool, "tool_input": inp}).encode(), stdout=subprocess.PIPE)
    return "deny" if b'"deny"' in proc.stdout else "allow"


class Base(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.hr("init")
        self.wf = self.r.root / ".human-rights"
        self.config = self.wf / "config.yaml"

    def tearDown(self):
        self.r.cleanup()

    def ws(self):
        return Workspace(self.r.root)

    def effective(self):
        return self.ws().config()["autonomy"]["effective"]

    def owner_sets(self, profile):
        """The owner's way: a sealed boundary, then the profile, decided at a terminal."""
        if not (self.wf / "policy.yaml").exists():
            self.r.policy(LIMITS)
        code, out = self.r.hr("autonomy", "set", profile, "--by", "owner")
        self.assertEqual(code, 0, out)

    def hand_edit(self, profile):
        set_section(self.config, "autonomy", {"profile": profile})

    def start(self, axes=L3_AXES, *extra):
        self.r.hr("new", "Multi-vehicle control", "--slug", "multi-drone")
        return self.r.hr("classify", "--axes", axes, *ONE, *extra)

    def gates(self):
        return self.r.state()["required_gates"]


class DefaultTest(Base):
    def test_the_default_is_plan_reviewed_and_changes_nothing(self):
        cfg = self.ws().config()
        self.assertEqual(cfg["autonomy"]["effective"], "plan-reviewed")
        self.assertEqual(cfg["routing"]["intent_only_modes"], [])
        self.assertEqual(cfg["routing"]["final_gate_modes"], ["L3"])
        self.assertFalse(cfg["oracle"]["enabled"])
        self.assertEqual(cfg["autonomy"]["notes"], [])

    def test_a_config_without_the_key_is_plan_reviewed(self):
        text = self.config.read_text(encoding="utf-8").replace("autonomy:\n  profile: plan-reviewed\n", "")
        self.config.write_text(text, encoding="utf-8")
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_show_lists_the_three_profiles_with_what_each_gives_up(self):
        code, out = self.r.hr("autonomy")
        self.assertEqual(code, 0, out)
        for name in autonomy.PROFILES:
            self.assertIn(name, out)
        self.assertIn("You give up", out)
        self.assertIn("* plan-reviewed", out)


class OwnerDecisionTest(Base):
    def test_loosening_at_a_terminal_writes_config_seal_and_log(self):
        self.owner_sets("risk-autonomous")
        self.assertIn("profile: risk-autonomous", self.config.read_text(encoding="utf-8"))
        seal = json.loads((self.wf / "autonomy.seal").read_text(encoding="utf-8"))
        self.assertEqual((seal["profile"], seal["by"], seal["via"]), ("risk-autonomous", "owner", "cli"))
        log = [json.loads(x) for x in (self.wf / "autonomy-log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["action"], e["from"], e["to"]) for e in log],
                         [("loosen", "plan-reviewed", "risk-autonomous")])
        self.assertEqual(self.effective(), "risk-autonomous")

    def test_loosening_without_a_human_is_refused_and_changes_nothing(self):
        self.r.policy(LIMITS)
        with no_terminal():
            code, out = self.r.hr("autonomy", "set", "intent-driven", "--by", "agent")
        self.assertEqual(code, 3, out)
        self.assertIn("terminal", out)
        code, out = self.r.hr("autonomy", "set", "intent-driven")
        self.assertEqual(code, 2, out)
        self.assertFalse((self.wf / "autonomy.seal").exists())
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_a_quote_must_come_from_a_real_message(self):
        self.r.policy(LIMITS)
        code, out = self.r.hr("autonomy", "set", "risk-autonomous", "--quote", "let it plan on its own")
        self.assertEqual(code, 3, out)
        self.r.say("OK, let it plan on its own inside the limits")
        code, out = self.r.hr("autonomy", "set", "risk-autonomous", "--quote", "let it plan on its own")
        self.assertEqual(code, 0, out)
        seal = json.loads((self.wf / "autonomy.seal").read_text(encoding="utf-8"))
        self.assertEqual((seal["via"], seal["quote"]), ("chat", "let it plan on its own"))
        self.assertIn("prompt_sha256", seal)
        self.assertEqual(self.effective(), "risk-autonomous")

    def test_it_needs_a_sealed_boundary_with_limits(self):
        for text, why in ((None, "no sealed policy"), ("deny_paths: [vendor/**]\n", "no limits")):
            if text:
                self.r.policy(text)
            code, out = self.r.hr("autonomy", "set", "risk-autonomous", "--by", "owner")
            self.assertEqual(code, 3, why + out)
            self.assertIn("change boundary", out)
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_an_unsealed_policy_is_no_boundary(self):
        self.r.write(".human-rights/policy.yaml", LIMITS)
        code, out = self.r.hr("autonomy", "set", "risk-autonomous", "--by", "owner")
        self.assertEqual(code, 3, out)
        self.assertIn("sealed", out)

    def test_tightening_needs_no_quote_and_is_recorded(self):
        self.owner_sets("intent-driven")
        with no_terminal():
            code, out = self.r.hr("autonomy", "set", "risk-autonomous")
        self.assertEqual(code, 0, out)
        self.assertIn("tightened", out)
        self.assertEqual(self.effective(), "risk-autonomous")
        seal = json.loads((self.wf / "autonomy.seal").read_text(encoding="utf-8"))
        self.assertEqual(seal["via"], "unquoted")
        log = [json.loads(x) for x in (self.wf / "autonomy-log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(log[-1]["action"], "tighten")

    def test_going_back_up_after_a_tightening_needs_the_owner_again(self):
        self.owner_sets("intent-driven")
        self.r.hr("autonomy", "set", "plan-reviewed")
        self.hand_edit("intent-driven")
        self.assertEqual(self.effective(), "plan-reviewed")
        with no_terminal():
            code, out = self.r.hr("autonomy", "set", "intent-driven", "--by", "agent")
        self.assertEqual(code, 3, out)
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_an_unknown_profile_is_refused(self):
        code, out = self.r.hr("autonomy", "set", "autopilot", "--by", "owner")
        self.assertEqual(code, 2, out)
        self.assertIn("plan-reviewed", out)

    def test_the_change_is_an_event_on_the_active_feature(self):
        self.start(L0_AXES)
        self.owner_sets("risk-autonomous")
        events = [e for e in self.ws().resolve(None).events() if e["event"] == "autonomy_changed"]
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["action"], events[0]["before"], events[0]["after"]),
                         ("loosen", "plan-reviewed", "risk-autonomous"))
        self.assertEqual(events[0]["actor"], "human:owner")


class ConfigEditCannotLoosenTest(Base):
    def test_a_hand_edit_with_no_owner_decision_is_ignored_and_said(self):
        self.r.policy(LIMITS)
        self.hand_edit("intent-driven")
        cfg = self.ws().config()
        self.assertEqual(cfg["autonomy"]["effective"], "plan-reviewed")
        self.assertEqual(cfg["autonomy"]["requested"], "intent-driven")
        self.assertEqual(cfg["routing"]["final_gate_modes"], ["L3"])
        self.assertFalse(cfg["oracle"]["enabled"])
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertIn("Editing config.yaml cannot loosen it", out)
        self.assertEqual(self.gates(), {"design": True, "final": True})

    def test_an_edit_cannot_go_past_what_the_owner_decided(self):
        self.owner_sets("risk-autonomous")
        self.hand_edit("intent-driven")
        self.assertEqual(self.effective(), "risk-autonomous")
        self.assertEqual(self.ws().config()["routing"]["final_gate_modes"], ["L3", "L2"])

    def test_an_edit_may_tighten(self):
        self.owner_sets("intent-driven")
        self.hand_edit("plan-reviewed")
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_a_removed_or_forged_record_falls_back_to_the_strictest(self):
        self.owner_sets("risk-autonomous")
        seal = self.wf / "autonomy.seal"
        seal.write_text("not json", encoding="utf-8")
        self.assertEqual(self.effective(), "plan-reviewed")
        seal.write_text(json.dumps({"profile": "whatever"}), encoding="utf-8")
        self.assertEqual(self.effective(), "plan-reviewed")
        seal.unlink()
        self.assertEqual(self.effective(), "plan-reviewed")

    def test_an_unknown_profile_in_config_is_the_strictest_and_said(self):
        self.hand_edit("autopilot")
        cfg = self.ws().config()
        self.assertEqual(cfg["autonomy"]["effective"], "plan-reviewed")
        self.assertEqual([n["key"] for n in cfg["autonomy"]["notes"]], ["autonomy_note_unknown"])

    def test_losing_the_boundary_drops_the_profile_until_it_is_back(self):
        self.owner_sets("risk-autonomous")
        (self.wf / "policy.yaml").write_text("limits:\n  max_files: 9999\n", encoding="utf-8")
        cfg = self.ws().config()
        self.assertEqual(cfg["autonomy"]["effective"], "plan-reviewed")
        self.assertEqual(cfg["autonomy"]["notes"][0]["key"], "autonomy_note_fallback")
        code, out = self.r.hr("autonomy")
        self.assertIn("not in force", out)
        self.r.policy(LIMITS)
        self.assertEqual(self.effective(), "risk-autonomous")


class RiskAutonomousTest(Base):
    def setUp(self):
        super().setUp()
        self.owner_sets("risk-autonomous")

    def test_the_preset_is_made_of_existing_settings(self):
        cfg = self.ws().config()
        self.assertEqual(cfg["routing"]["intent_only_modes"], ["L2", "L3"])
        self.assertEqual(cfg["routing"]["final_gate_modes"], ["L3", "L2"])
        self.assertEqual(cfg["routing"]["design_gate_modes"], ["L2", "L3"])
        self.assertFalse(cfg["oracle"]["enabled"])

    def test_the_plan_can_change_after_approval_and_the_intent_cannot(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        fdir = install_example_plan(self.r)
        self.r.hr("transition", "planning")
        self.assertEqual(self.r.hr("transition", "awaiting_design_approval")[0], 0)
        self.assertEqual(self.r.hr("approve", "design", "--by", "alice")[0], 0)
        design = fdir / "design.md"
        design.write_text(design.read_text(encoding="utf-8") + "\nA new way to cut the work.\n", encoding="utf-8")
        f = self.ws().resolve(None)
        status = gates.design_status(f, f.state())
        self.assertTrue(status["valid"])
        self.assertFalse(status["plan_required"])

    def test_the_human_still_decides_at_the_end(self):
        self.start()
        self.assertEqual(self.gates(), {"design": True, "final": True})
        self.r.hr("new", "Tidy", "--slug", "tidy")
        code, out = self.r.hr("classify", "--axes", L0_AXES, *ONE)
        self.assertEqual(code, 0, out)

    def test_a_safety_flag_keeps_both_parts_required(self):
        self.start(L3_AXES, "--flags", "vehicle_command")
        f = self.ws().resolve(None)
        self.assertTrue(gates.plan_required(f, f.state()))
        self.assertEqual(self.gates(), {"design": True, "final": True})


class IntentDrivenTest(Base):
    def setUp(self):
        super().setUp()
        self.owner_sets("intent-driven")

    def test_the_preset_is_made_of_existing_settings(self):
        cfg = self.ws().config()
        self.assertEqual(cfg["routing"]["intent_only_modes"], ["L2", "L3"])
        self.assertEqual(cfg["routing"]["final_gate_modes"], [])
        self.assertTrue(cfg["oracle"]["enabled"])
        self.assertEqual(cfg["oracle"]["modes"], ["L2", "L3"])

    def test_an_unflagged_change_needs_intent_approval_and_no_final_one(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gates(), {"design": True, "final": False})
        f = self.ws().resolve(None)
        self.assertFalse(gates.plan_required(f, f.state()))

    def test_the_oracle_author_is_required(self):
        self.start()
        install_example_plan(self.r)
        code, out = self.r.hr("plan-check")
        self.assertEqual(code, 3, out)
        self.assertIn("oracle", out)

    def test_a_safety_flag_keeps_both_gates_and_both_parts(self):
        self.start(L3_AXES, "--flags", "physical_safety")
        self.assertEqual(self.gates(), {"design": True, "final": True})
        f = self.ws().resolve(None)
        self.assertTrue(gates.plan_required(f, f.state()))

    def test_a_floor_path_keeps_both_gates(self):
        self.r.floor('"migrations/**": L2\n')
        code, out = self.start(L0_AXES, "--paths", "migrations/001.sql")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.r.state()["mode"], "L2")
        self.assertEqual(self.gates(), {"design": True, "final": True})
        f = self.ws().resolve(None)
        self.assertTrue(gates.plan_required(f, f.state()))

    def test_a_boundary_trigger_keeps_both_gates(self):
        self.r.policy(LIMITS + 'triggers:\n  "api/**": L3\n')
        code, out = self.start(L0_AXES, "--paths", "api/public.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gates(), {"design": True, "final": True})
        self.assertIn("boundary trigger", " ".join(g["reason"] for g in self.r.state()["gate_reasons"]))

    def test_the_policy_limits_still_stop_the_agent(self):
        self.r.policy("limits:\n  max_files: 0\n")
        self.assertEqual(self.effective(), "intent-driven")
        self.start(L0_AXES)
        install_example_plan(self.r)
        self.assertEqual(self.r.hr("transition", "executing")[0], 0)
        self.r.write("src/new_one.py", "x = 1\n")
        self.r.commit("one more file")
        code, out = self.r.hr("transition", "verifying_tasks")
        self.assertEqual(code, 3, out)
        self.assertIn("[policy]", out)


class DefaultRoutingUnchangedTest(Base):
    def test_a_floor_path_adds_no_gate_under_the_default_profile(self):
        self.r.floor('"migrations/**": L2\n')
        code, out = self.start(L0_AXES, "--paths", "migrations/001.sql")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gates(), {"design": True, "final": False})
        self.assertFalse(any(g.get("sticky") for g in self.r.state()["gate_reasons"]))

    def test_route_reads_the_profile_from_the_config_it_is_given(self):
        axes = json.loads(L0_AXES)
        hits = [{"pattern": "src/**", "level": "L2", "paths": ["src/a.py"]}]
        plain = route(axes, [], {"routing": {"design_gate_modes": [], "final_gate_modes": []}}, hits)
        self.assertEqual(plain["gates"], [])
        strict = route(axes, [], {"routing": {"design_gate_modes": [], "final_gate_modes": []},
                                  "autonomy": {"effective": "intent-driven"}}, hits)
        self.assertEqual(sorted(g["gate"] for g in strict["gates"]), ["design", "final"])
        self.assertTrue(all(g["sticky"] for g in strict["gates"]))


class KoreanTest(Base):
    def test_the_choices_and_notes_follow_the_report_language(self):
        set_section(self.config, "docs", {"language": "ko"})
        code, out = self.r.hr("autonomy")
        self.assertEqual(code, 0, out)
        self.assertIn("적용 중인 자율성 프로파일", out)
        self.assertIn("않게 됩니다", out)
        self.r.policy(LIMITS)
        self.hand_edit("intent-driven")
        code, out = self.r.hr("autonomy")
        self.assertIn("config.yaml 을 고쳐서는 완화할 수 없습니다", out)


class HookTest(unittest.TestCase):
    def test_loosening_is_a_quoted_command_and_the_rest_is_not(self):
        for profile in ("risk-autonomous", "intent-driven"):
            for cmd in (f".human-rights/hr autonomy set {profile}", f".human-rights/hr autonomy set {profile} --by me",
                        f'python3 "/x/runtime/hr.py" autonomy set "{profile}"'):
                self.assertEqual(hook("Bash", command=cmd), "deny", cmd)
            self.assertEqual(hook("Bash", command=f'.human-rights/hr autonomy set {profile} --quote "ok"'), "allow")
        self.assertEqual(hook("Bash", command=".human-rights/hr autonomy set plan-reviewed"), "allow")
        self.assertEqual(hook("Bash", command=".human-rights/hr autonomy"), "allow")

    def test_the_record_cannot_be_written_by_the_agent_but_can_be_read(self):
        for name in ("autonomy.seal", "autonomy-log.jsonl"):
            self.assertEqual(hook("Write", file_path=f"/repo/.human-rights/{name}"), "deny")
            self.assertEqual(hook("Edit", file_path=f"C:\\repo\\.human-rights\\{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"echo x > .human-rights/{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"rm .workflow/{name}"), "deny")
            self.assertEqual(hook("Bash", command=f"cat .human-rights/{name}"), "allow")
        self.assertEqual(hook("Write", file_path="/repo/docs/autonomy.seal"), "allow")


if __name__ == "__main__":
    unittest.main()
