import hashlib,re,sys,os
# usage: python3 -I extract.py OUTDIR part1.txt part2.txt ...   (each part = the pasted text saved to a file)
out=sys.argv[1]; bad=0; n=0
for pf in sys.argv[2:]:
    t=open(pf,encoding="utf-8").read()
    m=re.match(r"#PART (\d+)/(\d+) body_sha256=([0-9a-f]{64})\n",t)
    e=re.search(r"#ENDPART (\d+)/(\d+)\n?$",t)
    if not m or not e: print("PART_BAD_FRAMING",pf); bad+=1; continue
    body=t[m.end():e.start()]
    ok=hashlib.sha256(body.encode()).hexdigest()==m.group(3)
    print("PART",m.group(1),"of",m.group(2),"BODY_HASH","OK" if ok else "MISMATCH"); bad+=not ok
    for f in re.finditer(r"#FILE (\S+) (\d+) ([0-9a-f]{64})\n(.*?)\n#ENDFILE \1\n",body,re.S):
        name,size,h,c=f.groups(); b=c.encode(); g=len(b)==int(size) and hashlib.sha256(b).hexdigest()==h
        print(" FILE",name,"OK" if g else "MISMATCH"); bad+=not g; n+=1
        p=os.path.join(out,name); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"wb").write(b)
print("FILES",n,"RESULT","PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
