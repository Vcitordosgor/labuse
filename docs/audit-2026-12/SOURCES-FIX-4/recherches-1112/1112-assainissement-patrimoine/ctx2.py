import sys,re,subprocess
pat=sys.argv[1]
for f in sys.argv[2:]:
    t=subprocess.run(['pdftotext','-q',f,'-'],capture_output=True,text=True).stdout
    t=re.sub(r'\s+',' ',t)
    print('===',f,len(t))
    for i,m in enumerate(re.finditer(pat,t,re.I)):
        if i>=8: break
        print('  ..',t[max(0,m.start()-250):m.end()+300])
