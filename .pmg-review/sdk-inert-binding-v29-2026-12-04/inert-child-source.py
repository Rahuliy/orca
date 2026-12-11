import hashlib,json,os,re,sys
expected={"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C"}
value=os.environ.get("__CF_USER_TEXT_ENCODING","")
match=re.fullmatch(r"0x([0-9a-fA-F]+):0x([0-9a-fA-F]+):0x([0-9a-fA-F]+)",value)
keys=sorted(os.environ)
ok=(keys==["LANG","LC_ALL","PATH","__CF_USER_TEXT_ENCODING"] and all(os.environ.get(k)==v for k,v in expected.items()) and hashlib.sha256(json.dumps(keys,sort_keys=True,separators=(",",":")).encode()).hexdigest()=="5bac7a27eebace0b99c15381a44da2f772e016b143196856652365241ee1186b" and hashlib.sha256(value.encode()).hexdigest()=="bfea86ae0b123713ac5b1af20b2dd4ead4f0bb81822ed654e80347e6fa420f3b" and os.getuid()==501 and bool(match and int(match.group(1),16)==os.getuid()))
(sys.stdout if ok else sys.stderr).write("PMG-SDK-INERT-V29-OK\n" if ok else "ENV_UID_HOLD\n")
(sys.stdout if ok else sys.stderr).flush()
sys.exit(0 if ok else 74)
