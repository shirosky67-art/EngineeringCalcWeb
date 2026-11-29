import os, sqlite3, json, secrets, base64, ast, operator
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

BASE=Path(__file__).resolve().parent
load_dotenv(BASE/".env")
UPLOADS=BASE/"static"/"uploads"; UPLOADS.mkdir(parents=True,exist_ok=True)
DB=BASE/"data.sqlite3"
ALLOWED={"png","jpg","jpeg","webp"}
app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY","change-this-secret")
app.config["MAX_CONTENT_LENGTH"]=8*1024*1024

def db():
    if "db" not in g:
        g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row
    return g.db
@app.teardown_appcontext
def close_db(e=None):
    c=g.pop("db",None)
    if c: c.close()

def init_db():
    c=sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'user')""")
    c.execute("""CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL DEFAULT '{}')""")
    c.execute("""CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,user_id INTEGER,username TEXT,filename TEXT,prompt TEXT,result TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    if not c.execute("SELECT id FROM users WHERE role='admin'").fetchone():
        c.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
          (os.environ.get("ADMIN_USERNAME","admin"),generate_password_hash(os.environ.get("ADMIN_PASSWORD","Admin123!Change")),"admin"))
    seeds=[
      ("calculator","Араа дамжуулалт — үндсэн",{"type":"gear","description":"Шулуун шүдтэй цилиндр арааны үндсэн хэмжээс"}),
      ("calculator","Могой арааны тооцоо",{"type":"gear_worm","description":"Могой араа ба хүрдний дамжуулах харьцаа, диаметр, төвийн зай"}),
      ("calculator","Цилиндр араа — шулуун шүд",{"type":"gear_spur","description":"Шулуун шүдтэй цилиндр арааны үндсэн геометр"}),
      ("calculator","Цилиндр араа — ташуу шүд",{"type":"gear_helical","description":"Ташуу шүдтэй цилиндр арааны геометр"}),
      ("calculator","Конус арааны тооцоо",{"type":"gear_bevel","description":"Конус арааны диаметр ба конусын өнцөг"}),
      ("calculator","Рак араа — эргэлт/шугаман хөдөлгөөн",{"type":"gear_rack","description":"Рак ба pinion эргэлтийг шугаман хөдөлгөөнд хувиргах"}),
      ("calculator","Голын тооцоо",{"type":"shaft","description":"Мушгилтын үндсэн тооцоо"}),
      ("calculator","Холхивчны тооцоо",{"type":"bearing","description":"Холхивчны ашиглалтын хугацаа"}),
      ("calculator","Пүршний тооцоо",{"type":"spring","description":"Цилиндр шахалтын пүрш"}),
      ("formula","Эргүүлэх момент",{"formula":"T = 9550·P/n","unit":"Н·м","explanation":"P — кВт, n — эрг/мин"}),
      ("formula","Арааны хуваах диаметр",{"formula":"d = m·z","unit":"мм","explanation":"m — модуль, z — шүдний тоо"}),
      ("formula","Холхивчны нас",{"formula":"L₁₀ = (C/P)^p","unit":"сая эргэлт","explanation":"C — даац, P — эквивалент ачаалал"}),
      ("attachment","Материалын лавлах",{"rows":[["Материал","E (ГПа)","G (ГПа)","ρ (кг/м³)"],["Ган","210","79","7850"],["Цутгамал төмөр","100","40","7200"],["Хөнгөн цагаан","70","26","2700"],["Хүрэл","105","42","8800"]]}),
      ("quiz","Арааны модуль",{"question":"m=3 мм, z=20 бол хуваах диаметр хэд вэ?","options":["23 мм","60 мм","17 мм","6.7 мм"],"answer":1}),
      ("quiz","Моментийн P нэгж",{"question":"T=9550·P/n томьёонд P ямар нэгжтэй вэ?","options":["Вт","кВт","МВт","ат.хүч"],"answer":1}),
    ]
    if not c.execute("SELECT id FROM items LIMIT 1").fetchone():
        c.executemany("INSERT INTO items(kind,title,content) VALUES(?,?,?)",
          [(k,t,json.dumps(v,ensure_ascii=False)) for k,t,v in seeds])
    gear_seeds=[
      ("Могой арааны тооцоо",{"type":"gear_worm","description":"Могой араа ба хүрдний дамжуулах харьцаа, диаметр, төвийн зай"}),
      ("Цилиндр араа — шулуун шүд",{"type":"gear_spur","description":"Шулуун шүдтэй цилиндр арааны үндсэн геометр"}),
      ("Цилиндр араа — ташуу шүд",{"type":"gear_helical","description":"Ташуу шүдтэй цилиндр арааны геометр"}),
      ("Конус арааны тооцоо",{"type":"gear_bevel","description":"Конус арааны диаметр ба конусын өнцөг"}),
      ("Рак араа — эргэлт/шугаман хөдөлгөөн",{"type":"gear_rack","description":"Рак ба pinion эргэлтийг шугаман хөдөлгөөнд хувиргах"}),
    ]
    for title,content in gear_seeds:
        if not c.execute("SELECT id FROM items WHERE kind='calculator' AND title=?",(title,)).fetchone():
            c.execute("INSERT INTO items(kind,title,content) VALUES('calculator',?,?)",(title,json.dumps(content,ensure_ascii=False)))
    c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('site_title','Инженерийн тооцоолуур')")
    c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('background','')")
    c.commit();c.close()
init_db()

def current_user():
    if not session.get("uid"): return None
    return db().execute("SELECT id,username,role FROM users WHERE id=?",(session["uid"],)).fetchone()
def login_required(f):
    @wraps(f)
    def wrapped(*a,**kw):
        if not current_user():
            flash("Энэ хэсэгт нэвтрэх шаардлагатай.","warning");return redirect(url_for("login"))
        return f(*a,**kw)
    return wrapped
def admin_required(f):
    @wraps(f)
    def wrapped(*a,**kw):
        u=current_user()
        if not u or u["role"]!="admin": abort(403)
        return f(*a,**kw)
    return wrapped
def site_settings():
    return {r["key"]:r["value"] for r in db().execute("SELECT * FROM settings")}
@app.context_processor
def inject(): return {"user":current_user(),"settings":site_settings()}
@app.template_filter("fromjson")
def fromjson_filter(value): return json.loads(value)

@app.route("/")
def home():
    calcs=db().execute("SELECT * FROM items WHERE kind='calculator' ORDER BY id").fetchall()
    return render_template("home.html",calculators=calcs)
@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form.get("username","").strip();pw=request.form.get("password","")
        if len(name)<3 or len(pw)<8: flash("Нэр 3+, нууц үг 8+ тэмдэгт байх ёстой.","danger")
        else:
            try:
                db().execute("INSERT INTO users(username,password,role) VALUES(?,?, 'user')",(name,generate_password_hash(pw)))
                db().commit();flash("Бүртгэл үүслээ. Нэвтэрнэ үү.","success");return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("Энэ хэрэглэгчийн нэр ашиглагдсан байна.","danger")
    return render_template("auth.html",mode="register")
@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        u=db().execute("SELECT * FROM users WHERE username=?",(request.form.get("username",""),)).fetchone()
        if u and check_password_hash(u["password"],request.form.get("password","")):
            session["uid"]=u["id"];return redirect(url_for("admin") if u["role"]=="admin" else url_for("home"))
        flash("Нэвтрэх нэр эсвэл нууц үг буруу.","danger")
    return render_template("auth.html",mode="login")
@app.route("/logout")
def logout(): session.clear();return redirect(url_for("home"))

def safe_math(expression,values):
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.Pow:operator.pow,ast.USub:operator.neg,ast.UAdd:operator.pos}
    def visit(n):
        if isinstance(n,ast.Expression): return visit(n.body)
        if isinstance(n,ast.Constant) and isinstance(n.value,(int,float)): return n.value
        if isinstance(n,ast.Name) and n.id in values: return values[n.id]
        if isinstance(n,ast.BinOp) and type(n.op) in ops:
            if isinstance(n.op,ast.Pow) and abs(visit(n.right))>8: raise ValueError("Exponent too large")
            return ops[type(n.op)](visit(n.left),visit(n.right))
        if isinstance(n,ast.UnaryOp) and type(n.op) in ops:return ops[type(n.op)](visit(n.operand))
        raise ValueError("Unsupported formula")
    return visit(ast.parse(expression,mode="eval"))
def calculator_result(kind,c,form):
    try:
        if kind=="custom":
            values={f["key"]:float(form.get(f["key"],"")) for f in c.get("fields",[])}
            result=safe_math(c.get("expression",""),values)
            return {"Хариу":result,"Нэгж":c.get("result_unit","")}
        if kind=="gear":
            m=float(form["m"]);z1=int(form["z1"]);z2=int(form["z2"])
            if min(m,z1,z2)<=0:raise ValueError
            return {"Дамжуулах харьцаа u":z2/z1,"d₁ (мм)":m*z1,"d₂ (мм)":m*z2,"Төвийн зай a (мм)":m*(z1+z2)/2,"Оройн диаметр dₐ₁ (мм)":m*(z1+2),"Ёроолын диаметр dᶠ₁ (мм)":m*(z1-2.5),"Шатлал p (мм)":3.14159265359*m}
        if kind in ("gear_spur","gear"):
            m=float(form["m"]);z1=int(form["z1"]);z2=int(form["z2"])
            if min(m,z1,z2)<=0:raise ValueError
            d1=m*z1;d2=m*z2
            return {"Харьцаа u=z₂/z₁":z2/z1,"Хуваах диаметр d₁ (мм)":d1,"Хуваах диаметр d₂ (мм)":d2,"Төвийн зай a (мм)":(d1+d2)/2,"Оройн диаметр dₐ₁ (мм)":d1+2*m,"Оройн диаметр dₐ₂ (мм)":d2+2*m,"Ёроолын диаметр dᶠ₁ (мм), ойролцоо":d1-2.5*m,"Ёроолын диаметр dᶠ₂ (мм), ойролцоо":d2-2.5*m,"Шүдний алхам p (мм)":3.14159265359*m}
        if kind=="gear_helical":
            mn=float(form["mn"]);beta=float(form["beta"]);z1=int(form["z1"]);z2=int(form["z2"])
            if min(mn,z1,z2)<=0 or not 0<=beta<45:raise ValueError
            import math
            mt=mn/math.cos(math.radians(beta));d1=mt*z1;d2=mt*z2
            return {"Хөндлөн модуль mₜ (мм)":mt,"Хуваах диаметр d₁ (мм)":d1,"Хуваах диаметр d₂ (мм)":d2,"Төвийн зай a (мм)":(d1+d2)/2,"Харьцаа u=z₂/z₁":z2/z1,"Хөндлөн алхам pₜ (мм)":math.pi*mt,"Нормаль алхам pₙ (мм)":math.pi*mn}
        if kind=="gear_bevel":
            m=float(form["m"]);z1=int(form["z1"]);z2=int(form["z2"]);sigma=float(form["sigma"])
            if min(m,z1,z2)<=0 or not 0<sigma<=180:raise ValueError
            import math
            d1=m*z1;d2=m*z2;S=math.radians(sigma)
            if abs(sigma-90)<1e-8:
                delta1=math.atan(z1/z2);delta2=math.atan(z2/z1)
            else:
                delta1=math.atan2(math.sin(S),z2/z1+math.cos(S));delta2=S-delta1
            R1=d1/(2*max(math.sin(delta1),1e-9));R2=d2/(2*max(math.sin(delta2),1e-9))
            return {"Хуваах диаметр d₁ (мм)":d1,"Хуваах диаметр d₂ (мм)":d2,"Харьцаа u=z₂/z₁":z2/z1,"Конусын өнцөг δ₁ (°)":math.degrees(delta1),"Конусын өнцөг δ₂ (°)":math.degrees(delta2),"Конусын зай R₁ (мм), ойролцоо":R1,"Конусын зай R₂ (мм), ойролцоо":R2}
        if kind=="gear_worm":
            m=float(form["m"]);starts=int(form["starts"]);z2=int(form["z2"]);q=float(form["q"])
            if min(m,starts,z2,q)<=0:raise ValueError
            d1=q*m;d2=m*z2
            return {"Дамжуулах харьцаа u=z₂/z₁":z2/starts,"Могойн хуваах диаметр d₁ (мм)":d1,"Хүрдний хуваах диаметр d₂ (мм)":d2,"Төвийн зай a (мм)":(d1+d2)/2,"Могойн эхлэл тоо z₁":starts,"Хүрдний шүд z₂":z2}
        if kind=="gear_rack":
            m=float(form["m"]);z=int(form["z"]);n=float(form["n"]);T=float(form["T"])
            if min(m,z,n,T)<=0:raise ValueError
            import math
            d=m*z;travel=math.pi*d;v=travel*n/60;F=2*T/(d/1000)
            return {"Pinion хуваах диаметр d (мм)":d,"1 эргэлтэд шилжих зай (мм)":travel,"Шугаман хурд v (мм/с)":v,"Оролтын момент T (Н·м)":T,"Рак дээрх хүч F (Н), идеал":F}
        if kind=="shaft":
            P=float(form["P"]);n=float(form["n"]);tau=float(form["tau"])
            if min(P,n,tau)<=0:raise ValueError
            T=9550*P/n;d=(16*T*1000/(3.14159265359*tau))**(1/3)
            return {"Момент T (Н·м)":T,"Диаметр d (мм)":d,"5 мм-ээр дээш дугуйруулсан":((int(d/5)+1)*5)}
        if kind=="bearing":
            C=float(form["C"]);P=float(form["P"]);n=float(form["n"]);p=float(form.get("p",3))
            if min(C,P,n,p)<=0:raise ValueError
            L=(C/P)**p;hours=L*1e6/(60*n)
            return {"L₁₀ (сая эргэлт)":L,"L₁₀h (цаг)":hours,"8ц/өдөр тооцсон жил":hours/(8*365)}
        if kind=="spring":
            d=float(form["d"]);D=float(form["D"]);N=float(form["N"]);F=float(form["F"]);G=float(form.get("G",79))
            if min(d,D,N,F,G)<=0:raise ValueError
            C=D/d;K=(4*C-1)/(4*C-4)+.615/C;k=G*1000*d**4/(8*D**3*N);tau=8*F*D*K/(3.14159265359*d**3)
            return {"Пүршний индекс C":C,"Wahl коэффициент K":K,"Хөшүүн k (Н/мм)":k,"Хотолт x (мм)":F/k,"Шүргэх хүчдэл τ (МПа)":tau}
    except Exception:return {"Алдаа":"Оруулсан өгөгдөл, томьёогоо шалгана уу."}
    return {"Тайлбар":"Энэ тооцоолуурт автомат бодолт тохируулаагүй байна."}

@app.route("/calculator/<int:item_id>",methods=["GET","POST"])
def calculator(item_id):
    it=db().execute("SELECT * FROM items WHERE id=? AND kind='calculator'",(item_id,)).fetchone()
    if not it:abort(404)
    c=json.loads(it["content"]);kind=c.get("type");result=None
    built={
      "gear":[("m","Модуль m (мм)",3),("z1","Жижиг арааны шүд z₁",20),("z2","Том арааны шүд z₂",50)],
      "gear_spur":[("m","Модуль m (мм)",3),("z1","Жижиг арааны шүд z₁",20),("z2","Том арааны шүд z₂",50)],
      "gear_helical":[("mn","Нормаль модуль mₙ (мм)",3),("beta","Шүдний налуу β (°)",20),("z1","Жижиг арааны шүд z₁",20),("z2","Том арааны шүд z₂",50)],
      "gear_bevel":[("m","Модуль m (мм)",3),("z1","Pinion шүд z₁",20),("z2","Gear шүд z₂",40),("sigma","Голын хоорондох өнцөг Σ (°)",90)],
      "gear_worm":[("m","Модуль m (мм)",3),("starts","Могойн эхлэл тоо z₁",2),("z2","Хүрдний шүд z₂",40),("q","Диаметрийн коэффициент q",10)],
      "gear_rack":[("m","Модуль m (мм)",3),("z","Pinion шүд z",20),("n","Эргэлт n (эрг/мин)",120),("T","Момент T (Н·м)",10)],
      "shaft":[("P","Чадал P (кВт)",50),("n","Эргэлт n (эрг/мин)",1500),("tau","Зөвшөөрөгдөх τ (МПа)",30)],
      "bearing":[("C","Даац C (кН)",30),("P","Ачаалал P (кН)",5),("n","Эргэлт n (эрг/мин)",1500),("p","Илтгэгч p",3)],
      "spring":[("d","Утас d (мм)",4),("D","Дундаж D (мм)",32),("N","Ороомог N",8),("F","Ачаалал F (Н)",300),("G","G (ГПа)",79)]}
    

    notes = {
        "gear_spur": [
            ("d = m × z", "Хуваах диаметр: модуль ба шүдний тооны үржвэр."),
            ("u = z₂ / z₁", "Дамжуулах харьцаа."),
            ("a = (d₁ + d₂) / 2", "Араануудын төвийн зай."),
            ("dₐ = m(z + 2)", "Оройн диаметр."),
            ("dᶠ ≈ m(z − 2.5)", "Ёроолын диаметр, ойролцоо."),
            ("p = πm", "Шүдний алхам.")
        ],
        "gear": [
            ("d = m × z", "Хуваах диаметр."),
            ("u = z₂ / z₁", "Дамжуулах харьцаа."),
            ("a = (d₁ + d₂) / 2", "Төвийн зай."),
            ("p = πm", "Шүдний алхам.")
        ],
        "gear_helical": [
            ("mₜ = mₙ / cosβ", "Хөндлөн модуль."),
            ("d = mₜ × z", "Хуваах диаметр."),
            ("a = (d₁ + d₂) / 2", "Төвийн зай."),
            ("u = z₂ / z₁", "Дамжуулах харьцаа."),
            ("pₜ = πmₜ", "Хөндлөн алхам."),
            ("pₙ = πmₙ", "Нормаль алхам.")
        ],
        "gear_bevel": [
            ("d₁ = m × z₁; d₂ = m × z₂", "Хоёр арааны хуваах диаметр."),
            ("u = z₂ / z₁", "Дамжуулах харьцаа."),
            ("δ₁ = atan(z₁ / z₂)", "90° голын өнцөгт эхний конусын өнцөг."),
            ("δ₂ = atan(z₂ / z₁)", "90° голын өнцөгт хоёр дахь конусын өнцөг.")
        ],
        "gear_worm": [
            ("u = z₂ / z₁", "Могойн эхлэл ба хүрдний шүдний харьцаа."),
            ("d₁ ≈ q × m", "Могойн хуваах диаметр."),
            ("d₂ = m × z₂", "Хүрдний хуваах диаметр."),
            ("a = (d₁ + d₂) / 2", "Төвийн зай.")
        ],
        "gear_rack": [
            ("d = m × z", "Pinion арааны хуваах диаметр."),
            ("s = π × d", "Нэг эргэлтэд шилжих шугаман зай."),
            ("v = s × n / 60", "Шугаман хурд."),
            ("F = 2T / (d / 1000)", "Идеал нөхцөл дэх хүч; үрэлт, алдагдлыг тооцоогүй.")
        ]
    }

    if request.method == "POST":
        result = calculator_result(kind, c, request.form)

    return render_template(
        "calculator.html",
        item=it,
        c=c,
        kind=kind,
        fields=built.get(kind, []),
        result=result,
        note=notes.get(kind, [])
    )

@app.route("/gears")
def gears():
    items=db().execute("SELECT * FROM items WHERE kind='calculator' AND content LIKE '%gear_%' ORDER BY id").fetchall()
    return render_template("gears.html",items=items)
@app.route("/formulas")
def formulas():return render_template("list.html",title="Томьёоны сан",items=db().execute("SELECT * FROM items WHERE kind='formula' ORDER BY id DESC").fetchall(),kind="formula")
@app.route("/attachments")
def attachments():return render_template("list.html",title="Хавсралт ба лавлах",items=db().execute("SELECT * FROM items WHERE kind='attachment' ORDER BY id DESC").fetchall(),kind="attachment")
@app.route("/quiz",methods=["GET","POST"])
@login_required
def quiz():
    items=db().execute("SELECT * FROM items WHERE kind='quiz' ORDER BY id").fetchall()
    if request.method=="POST":
        score=0;answers=[]
        for it in items:
            c=json.loads(it["content"]);picked=request.form.get(str(it["id"]));correct=int(c.get("answer",0))
            if picked is not None and int(picked)==correct:score+=1
            answers.append({"question":c.get("question"),"options":c.get("options",[]),"answer":correct,"picked":picked})
        return render_template("quiz_result.html",score=score,total=len(items),answers=answers)
    return render_template("quiz.html",items=items)

@app.route("/upload-solve",methods=["GET","POST"])
@login_required
def solve_image():
    result=None;filename=None;prompt=""
    if request.method=="POST":
        prompt=request.form.get("description","");f=request.files.get("image")
        if not f or not f.filename:flash("Зураг сонгоно уу.","danger")
        elif f.filename.rsplit(".",1)[-1].lower() not in ALLOWED:flash("PNG/JPG/WEBP файл зөвшөөрнө.","danger")
        else:
            filename=secrets.token_hex(5)+"_"+secure_filename(f.filename);path=UPLOADS/filename;f.save(path)
            key=os.environ.get("OPENAI_API_KEY")
            if key:
                try:
                    from openai import OpenAI
                    client=OpenAI(api_key=key);b64=base64.b64encode(path.read_bytes()).decode()
                    mime="image/jpeg" if path.suffix.lower() in (".jpg",".jpeg") else "image/"+path.suffix.lower().lstrip(".")
                    response=client.responses.create(model=os.environ.get("AI_MODEL","gpt-4o-mini"),input=[{"role":"user","content":[{"type":"input_text","text":"Монгол хэлээр инженерийн/математикийн бодлогыг уншиж, өгөгдөл, олох зүйл, томьёо, алхам, нэгж, хариу, тодорхойгүй хэсгийг бич. Таамаглаж зохиохгүй. "+prompt},{"type":"input_image","image_url":f"data:{mime};base64,{b64}"}]}])
                    result=response.output_text
                except Exception:result="AI холболт алдаа. API тохиргоог шалгана уу."
            else:result="AI API түлхүүр тохируулаагүй. Зураг хадгалагдсан; бодлогын өгөгдлөө текстээр оруулж болно."
            db().execute("INSERT INTO history(user_id,username,filename,prompt,result) VALUES(?,?,?,?,?)",(current_user()["id"],current_user()["username"],filename,prompt,result));db().commit()
    return render_template("solve.html",result=result,filename=filename,prompt=prompt)
@app.route("/my-history")
@login_required
def my_history():return render_template("history.html",rows=db().execute("SELECT * FROM history WHERE user_id=? ORDER BY created DESC",(current_user()["id"],)).fetchall(),admin=False)

@app.route("/admin")
@admin_required
def admin():
    counts={k:db().execute("SELECT count(*) FROM items WHERE kind=?",(k,)).fetchone()[0] for k in ("calculator","formula","quiz","attachment")}
    users=db().execute("SELECT id,username,role FROM users ORDER BY id").fetchall()
    recent=db().execute("SELECT * FROM history ORDER BY created DESC LIMIT 15").fetchall()
    return render_template("admin.html",counts=counts,users=users,recent=recent)
@app.route("/admin/items")
@admin_required
def admin_items():
    kind=request.args.get("kind","calculator")
    if kind not in ("calculator","formula","quiz","attachment"):kind="calculator"
    return render_template("admin_items.html",kind=kind,items=db().execute("SELECT * FROM items WHERE kind=? ORDER BY id DESC",(kind,)).fetchall())
def normalize_editor(kind,form):
    title=form.get("title","").strip()
    if kind=="formula":
        c={"formula":form.get("formula","").strip(),"unit":form.get("unit","").strip(),"explanation":form.get("explanation","").strip()}
    elif kind=="attachment":
        try:c={"description":form.get("description",""),"rows":json.loads(form.get("table_json","[]"))}
        except:raise ValueError("Хүснэгтийн мэдээлэл алдаатай.")
    elif kind=="quiz":
        opts=[form.get("option"+str(i),"").strip() for i in range(1,5)]
        if not form.get("question","").strip() or any(not x for x in opts):raise ValueError("Асуулт болон 4 сонголтыг бөглөнө үү.")
        answer=int(form.get("answer",0))
        c={"question":form.get("question","").strip(),"options":opts,"answer":answer,"explanation":form.get("explanation","")}
    elif kind=="calculator":
        typ=form.get("calc_type","gear")
        c={"type":typ,"description":form.get("description","")}
        if typ=="custom":
            try:fields=json.loads(form.get("fields_json","[]"))
            except:raise ValueError("Өгөгдлийн жагсаалт алдаатай.")
            expr=form.get("expression","").strip()
            if not fields or not expr:raise ValueError("Оролтын өгөгдөл болон томьёог оруулна.")
            c.update({"fields":fields,"expression":expr,"result_unit":form.get("result_unit","")})
    else:raise ValueError("Ангилал буруу.")
    if not title:raise ValueError("Нэр/гарчиг шаардлагатай.")
    return title,c
@app.route("/admin/item/new",methods=["GET","POST"])
@admin_required
def new_item():
    kind=request.args.get("kind","formula")
    if kind not in ("calculator","formula","quiz","attachment"):kind="formula"
    if request.method=="POST":
        try:
            title,c=normalize_editor(kind,request.form)
            db().execute("INSERT INTO items(kind,title,content) VALUES(?,?,?)",(kind,title,json.dumps(c,ensure_ascii=False)));db().commit()
            flash("Шинэ мэдээлэл нэмэгдлээ.","success");return redirect(url_for("admin_items",kind=kind))
        except Exception as e:flash(str(e),"danger")
    return render_template("item_edit.html",item=None,kind=kind,c={})
@app.route("/admin/item/<int:item_id>",methods=["GET","POST"])
@admin_required
def edit_item(item_id):
    it=db().execute("SELECT * FROM items WHERE id=?",(item_id,)).fetchone()
    if not it:abort(404)
    c=json.loads(it["content"]);kind=it["kind"]
    if request.method=="POST":
        try:
            title,nc=normalize_editor(kind,request.form)
            db().execute("UPDATE items SET title=?,content=? WHERE id=?",(title,json.dumps(nc,ensure_ascii=False),item_id));db().commit()
            flash("Засвар хадгалагдлаа.","success");return redirect(url_for("admin_items",kind=kind))
        except Exception as e:flash(str(e),"danger")
    return render_template("item_edit.html",item=it,kind=kind,c=c)
@app.route("/admin/item/<int:item_id>/delete",methods=["POST"])
@admin_required
def delete_item(item_id):
    it=db().execute("SELECT kind FROM items WHERE id=?",(item_id,)).fetchone()
    if it:
        db().execute("DELETE FROM items WHERE id=?",(item_id,));db().commit();flash("Мэдээлэл устлаа.","success")
    return redirect(url_for("admin_items",kind=it["kind"] if it else "formula"))
@app.route("/admin/user/<int:user_id>/delete",methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id==current_user()["id"]:flash("Өөрийн бүртгэлийг устгах боломжгүй.","warning")
    else:
        db().execute("DELETE FROM users WHERE id=? AND role='user'",(user_id,));db().commit();flash("User бүртгэл устгалаа.","success")
    return redirect(url_for("admin"))
@app.route("/admin/history")
@admin_required
def admin_history():return render_template("history.html",rows=db().execute("SELECT * FROM history ORDER BY created DESC").fetchall(),admin=True)
@app.route("/admin/settings",methods=["GET","POST"])
@admin_required
def admin_settings():
    if request.method=="POST":
        title=request.form.get("site_title","").strip() or "Инженерийн тооцоолуур"
        db().execute("INSERT OR REPLACE INTO settings(key,value) VALUES('site_title',?)",(title,))
        f=request.files.get("background")
        if f and f.filename:
            ext=f.filename.rsplit(".",1)[-1].lower()
            if ext not in ALLOWED:flash("Зураг PNG/JPG/WEBP байх ёстой.","danger")
            else:
                fn="background_"+secrets.token_hex(6)+"."+ext;f.save(UPLOADS/fn)
                db().execute("INSERT OR REPLACE INTO settings(key,value) VALUES('background',?)",(url_for("static",filename="uploads/"+fn),))
        if request.form.get("clear_bg"):db().execute("INSERT OR REPLACE INTO settings(key,value) VALUES('background','')")
        db().commit();flash("Тохиргоо хадгалагдлаа.","success")
    return render_template("settings_admin.html")
@app.errorhandler(403)
def forbidden(e):return render_template("error.html",code=403,message="Admin эрхтэй хэрэглэгч нэвтрэх боломжтой."),403
@app.errorhandler(404)
def notfound(e):return render_template("error.html",code=404,message="Хуудас олдсонгүй."),404
if __name__=="__main__":app.run(debug=True)

