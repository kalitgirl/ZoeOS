from pathlib import Path
import hashlib,json,zipfile
from .release_state import ValidationResult
class ValidationRegistry:
    def __init__(self):self._v={}
    def register(self,n,f):self._v[n]=f
    def run(self,n,c):
        if n not in self._v:return ValidationResult(n,False,"validator_not_registered")
        try:return self._v[n](c)
        except Exception as e:return ValidationResult(n,False,f"validator_error: {e}")
def artifact_exists(c):
    p=Path(c["artifact_path"]);return ValidationResult("artifact_exists",p.exists() and p.is_file() and p.stat().st_size>0)
def smoke_tests(c):
    p=Path(c["smoke_result_path"]);return ValidationResult("smoke_tests",p.exists() and json.loads(p.read_text()).get("overall")=="pass")
def external_sha256(c):
    p=Path(c["artifact_path"]);s=Path(c["sha256_path"])
    if not p.exists() or not s.exists():return ValidationResult("external_sha256",False,"missing")
    exp=s.read_text().split()[0];act=hashlib.sha256(p.read_bytes()).hexdigest()
    return ValidationResult("external_sha256",exp.lower()==act.lower(),f"expected={exp}; actual={act}")
def zip_crc(c):
    try:
        with zipfile.ZipFile(c["artifact_path"]) as z:bad=z.testzip()
        return ValidationResult("zip_crc",bad is None,"ok" if bad is None else str(bad))
    except Exception as e:return ValidationResult("zip_crc",False,str(e))
def default_registry():
    r=ValidationRegistry()
    for n,f in [("artifact_exists",artifact_exists),("smoke_tests",smoke_tests),("external_sha256",external_sha256),("zip_crc",zip_crc)]:r.register(n,f)
    return r
