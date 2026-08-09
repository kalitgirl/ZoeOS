import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.skill_registry import SkillSpec,SkillRegistry
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.attachment_context import build_attachment_context,prompt_enrichment_summary
from zoeos_integration.orchestrator import ZoeOrchestrator
r=SkillRegistry([SkillSpec("animation","a","Animation","x"),SkillSpec("voice","v","Voice","x"),SkillSpec("forge","f","Forge","x"),SkillSpec("web","w","Web","x",requires_internet=True)])
assert {s.skill_id for s in r.available(False)}=={"animation","voice","forge"}
a=AvatarActivityController(); o=ZoeOrchestrator(r,ConnectivityState(False),a); x=o.begin_web_retrieval(); assert not x["started"] and x["avatar"]["prop"] is None
o=ZoeOrchestrator(r,ConnectivityState(True),a); x=o.begin_web_retrieval(); assert x["started"] and x["avatar"]["prop"]=="smartphone"; assert o.finish_web_retrieval()["avatar"]["prop"] is None
items=[build_attachment_context("a.png",b"1","image/png"),build_attachment_context("a.wav",b"2","audio/wav"),build_attachment_context("a.pdf",b"3","application/pdf"),build_attachment_context("a.mp4",b"4","video/mp4")]; c=prompt_enrichment_summary(items); assert set(c["categories"])=={"image","audio","document","video"}
m=json.loads((Path(__file__).resolve().parents[1]/"ZOEOS_SYSTEM_MANIFEST.json").read_text()); assert m["product_model"]=="single_app_single_chatbox" and m["internet"]["fake_search_animation_forbidden"] and m["uploads"]["prompt_enrichment"]
print(json.dumps({"single_chat_skill_registry":"pass","real_web_event_phone_avatar":"pass","offline_no_fake_phone":"pass","multimodal_prompt_enrichment":"pass"},indent=2))
