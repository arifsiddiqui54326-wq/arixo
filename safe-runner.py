"""GitHub runner entrypoint; renders a Short and exposes only encrypted bytes."""
import base64, hashlib, json, os, re, subprocess, sys
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def load_inputs(raw):
    i=raw.get("inputs",{})
    job=i.get("job_id","")
    if not re.fullmatch(r"veytroma-[a-f0-9]{32}",job): raise ValueError("job identity")
    blob=i.get("manifest_b64","")
    if len(blob)>45000: raise ValueError("manifest size")
    x=json.loads(base64.b64decode(blob,validate=True))
    pub=serialization.load_pem_public_key(x["publicKey"].encode())
    if not isinstance(pub,rsa.RSAPublicKey) or pub.key_size!=3072: raise ValueError("receiver key")
    src=x["shortSections"]
    if not isinstance(src,list) or not 1<=len(src)<=8: raise ValueError("section count")
    out=[]
    for s in src:
        title, spoken, captions=(str(s.get(k,"")).strip() for k in ("title","spokenLines","captionLines"))
        if not 1<=len(title)<=100 or not 1<=len(spoken)<=650 or not 1<=len(captions)<=650:
            raise ValueError("section content")
        if any("<" in a or ">" in a or "http://" in a or "https://" in a for a in (title,spoken,captions)):
            raise ValueError("only plain text in sections")
        out.append({"title":title,"headline":title,"spokenLines":spoken,"captionLines":captions})
    return job,pub,out

def pack(video,job,pub):
    if not 12<=len(video)<=20000000 or video[4:8]!=b"ftyp": raise ValueError("short file format/size")
    nonce=os.urandom(12);key=os.urandom(32)
    wrapped=pub.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    return len(wrapped).to_bytes(2,"big")+wrapped+b"VYT1"+nonce+AESGCM(key).encrypt(nonce,video,job.encode())

def main():
    root=Path.cwd()
    import render_studio as r
    job,pub,sections=load_inputs(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    rd=Path(os.environ["RUNNER_TEMP"])/"veytroma-safe"
    rd.mkdir(mode=0o700,exist_ok=False)
    p=rd/"short.mp4"
    os.environ.pop("ELEVENLABS_API_KEY",None)
    os.environ.pop("MANIFEST_B64",None)
    media=r.render_video_track(r.find_ffmpeg(),rd,sections,"Veytroma","", "hi-IN-MadhurNeural","+0%","+0Hz","",True,None,p)
    result=subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_type,width,height:format=duration","-of","json",str(p)],capture_output=True,check=True)
    m=json.loads(result.stdout)
    vv=next(s for s in m["streams"] if s["codec_type"]=="video")
    if vv["width"]>=vv["height"] or not any(s["codec_type"]=="audio" for s in m["streams"]) or not 1<=float(m["format"]["duration"])<=180:
        raise ValueError("short failed media QA")
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(p),"-map","0:v:0","-map","0:a:0","-f","null","-"],capture_output=True,check=True)
    video=p.read_bytes()
    (rd/"short.vyt").write_bytes(pack(video,job,pub))
    print("Short render and decode passed; encrypted output prepared")
if __name__=="__main__":
    try: main()
    except Exception as err: print("Render did not pass:",type(err).__name__);sys.exit(1)
