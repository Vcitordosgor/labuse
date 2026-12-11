import sys,re,subprocess
for f in sys.argv[1:]:
    t=subprocess.run(['pdftotext','-q',f,'-'],capture_output=True,text=True).stdout
    t=re.sub(r'\s+',' ',t)
    print('===',f)
    n=0
    for m in re.finditer(r'zonage (d.assainissement|des eaux usées|eaux usées|d.assainissement collectif)',t,re.I):
        print('  ..',t[max(0,m.start()-200):m.end()+220]); n+=1
        if n>=3: break
