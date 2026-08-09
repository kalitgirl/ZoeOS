from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,mimetypes
MEDIA={"image":{"image/jpeg","image/png","image/webp","image/gif","image/heic"},"audio":{"audio/mpeg","audio/wav","audio/x-wav","audio/mp4","audio/flac","audio/aac"},"video":{"video/mp4","video/quicktime","video/webm"}}
DOC={".pdf",".docx",".txt",".md",".rtf",".odt",".csv",".json",".yaml",".yml",".py",".js",".ts"}; ARCH={".zip",".tar",".gz",".7z"}
@dataclass
class AttachmentContext:
    filename:str; media_type:str; category:str; sha256:str; purpose:str="prompt_context"; persistence:str="conversation"; extracted_metadata:dict|None=None
    def to_dict(self):
        d=asdict(self); d["extracted_metadata"]=self.extracted_metadata or {}; return d
def classify(filename,mime_type=None):
    mt=mime_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    for c,ts in MEDIA.items():
        if mt in ts: return c,mt
    ext=Path(filename).suffix.lower()
    return ("document",mt) if ext in DOC else (("archive",mt) if ext in ARCH else ("file",mt))
def build_attachment_context(filename,content,mime_type=None,**kw):
    c,mt=classify(filename,mime_type); return AttachmentContext(Path(filename).name,mt,c,hashlib.sha256(content).hexdigest(),kw.get("purpose","prompt_context"),kw.get("persistence","conversation"),kw.get("extracted_metadata") or {})
def prompt_enrichment_summary(items): return {"attachment_count":len(items),"categories":sorted({x.category for x in items}),"references":[x.to_dict() for x in items]}
