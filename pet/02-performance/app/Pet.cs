using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Compression;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("绯月桌宠")]
[assembly: AssemblyProduct("绯月桌宠")]
[assembly: AssemblyVersion("0.1.1.0")]
[assembly: AssemblyDescription("绯月 Live2D AI 桌宠")]

static class Pet {
    public static string HomeDir;
    public static string Home { get { return HomeDir ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FeiyuePet"); } }
    public static bool Test;
    public static bool Shot;
    public static string Report { get { return Path.Combine(Home,"self-test.txt"); } }
    public static string Loader;
    public static Stream Resource(string name) { return typeof(Pet).Assembly.GetManifestResourceStream(name); }
    static byte[] Read(string name) {
        using(var s=Resource(name)) using(var m=new MemoryStream()){ s.CopyTo(m); return m.ToArray(); }
    }
    static string Digest(byte[] bytes) {
        using(var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","");
    }
    static bool Writable(string dir) {
        try {
            Directory.CreateDirectory(dir);
            string probe=Path.Combine(dir,"write-test-"+Guid.NewGuid().ToString("N")+".tmp");
            File.WriteAllText(probe,"ok");
            File.Delete(probe);
            return true;
        } catch { return false; }
    }
    static string ChooseHome() {
        string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FeiyuePet");
        string portable=Path.Combine(Path.GetDirectoryName(Application.ExecutablePath),"petdata");
        string custom=Environment.GetEnvironmentVariable("FEIYUE_PET_HOME");
        if(!string.IsNullOrWhiteSpace(custom) && Writable(custom)) return custom;
        if(Writable(local)) {
            string saved=Path.Combine(portable,"window.txt");
            string current=Path.Combine(local,"window.txt");
            if(!File.Exists(current) && File.Exists(saved)) {
                try { File.Copy(saved,current,false); } catch(IOException) {}
            }
            return local;
        }
        if(Writable(portable)) return portable;
        throw new IOException("用户目录和桌宠备用目录都无法写入。");
    }
    public static void LogError(string text) {
        try {
            string dir=Path.GetDirectoryName(Application.ExecutablePath);
            File.AppendAllText(Path.Combine(dir,"pet-error.log"), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" "+text+"\r\n");
        } catch { }
    }
    [STAThread]
    static int Main(string[] args) {
        Shot=Array.IndexOf(args,"--shot")>=0;
        Test=Array.IndexOf(args,"--self-test")>=0 || Shot;
        try {
            HomeDir=ChooseHome();
            Directory.CreateDirectory(Home);
            if(Test) File.WriteAllText(Report,"Starting");
            AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender,ResolveEventArgs e) {
                string n=new AssemblyName(e.Name).Name;
                if(n=="Microsoft.Web.WebView2.Core" || n=="Microsoft.Web.WebView2.WinForms")
                    return Assembly.Load(Read(n+".dll"));
                return null;
            };
            byte[] dll=Read("WebView2Loader.dll");
            string hash=Digest(dll);
            Loader=Path.Combine(Home,"runtime",hash.Substring(0,16));
            Directory.CreateDirectory(Loader);
            string path=Path.Combine(Loader,"WebView2Loader.dll");
            if(!File.Exists(path)) {
                string temp=Path.Combine(Loader,Guid.NewGuid().ToString("N")+".tmp");
                File.WriteAllBytes(temp,dll);
                try { File.Move(temp,path); } catch(IOException){ if(!File.Exists(path)) throw; }
                finally { if(File.Exists(temp)) File.Delete(temp); }
            }
            if(Digest(File.ReadAllBytes(path))!=hash) throw new IOException("WebView2 组件校验失败。");
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Start();
        } catch(Exception e) { Fail(e); }
        return Environment.ExitCode;
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Start() { Application.Run(new PetForm()); }
    public static void Fail(Exception e) {
        Environment.ExitCode=1;
        LogError(e.ToString());
        if(Test) { try { File.WriteAllText(Report,e.ToString()); } catch {} return; }
        string msg = e is FileNotFoundException || e.GetType().Name.Contains("RuntimeNotFound")
            ? "请安装或修复 Microsoft Edge WebView2 运行时后重试。" : "无法启动桌宠。";
        MessageBox.Show(msg+"\r\n"+e.Message,"绯月桌宠",MessageBoxButtons.OK,MessageBoxIcon.Error);
    }
}

sealed class PetForm : Form {
    const string Root = "http://127.0.0.1:18753/?pet=1";
    const int BackendPort = 18753;
    const int GWL_EXSTYLE = -20;
    const int WS_EX_LAYERED = 0x80000;
    const int WS_EX_TRANSPARENT = 0x20;
    const uint LWA_ALPHA = 0x2;
    const int WM_NCLBUTTONDOWN = 0xA1;
    const int HTCAPTION = 2;

    [StructLayout(LayoutKind.Sequential)] struct MARGINS { public int Left,Right,Top,Bottom; }
    [StructLayout(LayoutKind.Sequential)] struct POINT { public int X,Y; }
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hWnd,int msg,IntPtr wParam,IntPtr lParam);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr hWnd,int index);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr hWnd,int index,int newLong);
    [DllImport("user32.dll")] static extern bool SetLayeredWindowAttributes(IntPtr hwnd,uint crKey,byte bAlpha,uint dwFlags);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT lpPoint);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hWnd,IntPtr after,int x,int y,int cx,int cy,uint flags);
    [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr hwnd,ref MARGINS margins);

    readonly WebView2 view = new WebView2();
    CoreWebView2Environment env;
    CoreWebView2 web;
    Icon appIcon;
    NotifyIcon tray;
    ContextMenuStrip menu;
    System.Windows.Forms.Timer hitTimer;
    Process backend;
    Process gptSovits;
    bool startedBackend;
    bool startedGptSovits;
    readonly object hitLock = new object();
    List<float[]> hitRects = new List<float[]>();
    bool clickThrough;
    bool forceClickThrough;
    int hitMessages;

    public PetForm() {
        appIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Text = "绯月桌宠";
        if(appIcon != null) Icon = appIcon;
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        BackColor = Color.Black;
        Size = new Size(460,640);
        TopMost = true;
        LoadState();
        if(Pet.Shot) TopMost = false;
        view.Dock = DockStyle.Fill;
        view.DefaultBackgroundColor = Color.Transparent;
        view.AllowExternalDrop = false;
        Controls.Add(view);
        BuildMenu();
        hitTimer = new System.Windows.Forms.Timer();
        hitTimer.Interval = 70;
        hitTimer.Tick += HitTick;
        if(Pet.Test && !Pet.Shot) { Opacity = 0; ShowInTaskbar = false; }
        Shown += Ready;
        FormClosed += OnClosed;
        hitTimer.Start();
    }

    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        try {
            var m = new MARGINS();
            m.Left = -1; m.Right = -1; m.Top = -1; m.Bottom = -1;
            DwmExtendFrameIntoClientArea(Handle, ref m);
        } catch { }
    }

    protected override void OnPaintBackground(PaintEventArgs e) {
        // 不绘制背景，让 DWM 玻璃透出桌面
    }

    void LoadState() {
        try {
            string path = Path.Combine(Pet.Home,"window.txt");
            if(File.Exists(path)) {
                string[] parts = File.ReadAllText(path).Split(',');
                int x, y;
                if(parts.Length >= 2 && int.TryParse(parts[0], out x) && int.TryParse(parts[1], out y)) {
                    if(x > -30000 && y > -30000) Location = new Point(x,y);
                }
                if(parts.Length >= 3) TopMost = parts[2] != "0";
            } else {
                Rectangle area = Screen.PrimaryScreen.WorkingArea;
                Location = new Point(area.Right - Width - 40, area.Bottom - Height - 40);
            }
        } catch { }
    }

    void SaveState() {
        if(Pet.Test) return;
        try {
            string topmost = TopMost ? "1" : "0";
            File.WriteAllText(Path.Combine(Pet.Home,"window.txt"), Left + "," + Top + "," + topmost);
        } catch { }
    }

    void BuildMenu() {
        menu = new ContextMenuStrip();
        var top = new ToolStripMenuItem("窗口置顶");
        top.Checked = TopMost;
        top.CheckOnClick = true;
        top.CheckedChanged += delegate(object s, EventArgs e) { TopMost = top.Checked; SaveState(); };
        var chat = new ToolStripMenuItem("和绯月说话");
        chat.Click += delegate(object s, EventArgs e) { Show(); Activate(); SendToPage("focus-input"); };
        var settings = new ToolStripMenuItem("打开设置");
        settings.Click += delegate(object s, EventArgs e) { Show(); Activate(); SendToPage("open-settings"); };
        var through = new ToolStripMenuItem("整窗点击穿透");
        through.CheckOnClick = true;
        through.CheckedChanged += delegate(object s, EventArgs e) { forceClickThrough = through.Checked; };
        var hide = new ToolStripMenuItem("隐藏到托盘");
        hide.Click += delegate(object s, EventArgs e) { Hide(); };
        var quit = new ToolStripMenuItem("退出");
        quit.Click += delegate(object s, EventArgs e) { Close(); };
        menu.Items.Add(top);
        menu.Items.Add(through);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(chat);
        menu.Items.Add(settings);
        menu.Items.Add(hide);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(quit);
        tray = new NotifyIcon();
        tray.Icon = appIcon;
        tray.Text = "绯月桌宠";
        tray.Visible = true;
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate(object s, EventArgs e) {
            if(Visible) Hide(); else { Show(); Activate(); }
        };
    }

    async void Ready(object sender, EventArgs e) {
        try {
            CoreWebView2Environment.SetLoaderDllFolderPath(Pet.Loader);
            CoreWebView2Environment created = null;
            Exception envError = null;
            try { created = await CreateEnv(Pet.Home); }
            catch(Exception first) { envError = first; }
            if(envError != null) {
                Pet.LogError("WebView2 env failed at " + Pet.Home + ": " + envError);
                string portable = Path.Combine(Path.GetDirectoryName(Application.ExecutablePath),"petdata");
                if(string.Equals(portable, Pet.Home, StringComparison.OrdinalIgnoreCase))
                    throw new Exception("WebView2 初始化失败: " + envError.Message);
                Pet.HomeDir = portable;
                Directory.CreateDirectory(Pet.Home);
                created = await CreateEnv(Pet.Home);
            }
            env = created;
            await view.EnsureCoreWebView2Async(env);
            if(IsDisposed) return;
            web = view.CoreWebView2;
            web.Settings.AreDevToolsEnabled = Pet.Test;
            web.Settings.AreDefaultContextMenusEnabled = false;
            web.Settings.IsZoomControlEnabled = false;
            web.Settings.IsStatusBarEnabled = false;
            web.Settings.AreBrowserAcceleratorKeysEnabled = false;
            web.Settings.AreHostObjectsAllowed = false;
            web.Settings.IsPasswordAutosaveEnabled = false;
            web.Settings.IsGeneralAutofillEnabled = false;
            web.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs a) {
                a.Cancel = !a.Uri.StartsWith(Root, StringComparison.Ordinal);
            };
            web.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs a) { a.Handled = true; };
            web.ContextMenuRequested += delegate(object s, CoreWebView2ContextMenuRequestedEventArgs a) {
                a.Handled = true;
                BeginInvoke((Action)ShowMenuAtCursor);
            };
            web.WebMessageReceived += OnWebMessage;
            await Task.Run(new Action(delegate { StartBackend(); StartGptSoVits(); }));
            web.Navigate(Root);
            if(Pet.Shot) await ShotTest();
            else if(Pet.Test) await SelfTest();
        } catch(Exception ex) {
            if(!IsDisposed) { Pet.Fail(ex); Close(); }
        }
    }

    async Task<CoreWebView2Environment> CreateEnv(string baseDir) {
        var options = new CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required");
        return await CoreWebView2Environment.CreateAsync(null,Path.Combine(baseDir,Pet.Test ? "TestProfile" : "Profile"),options);
    }

    void ShowMenuAtCursor() {
        try { if(menu != null) menu.Show(Cursor.Position); } catch { }
    }

    void SendToPage(string type) {
        try { if(web != null) web.PostWebMessageAsJson("{\"type\":\"" + type + "\"}"); } catch { }
    }

    void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e) {
        try {
            var ser = new JavaScriptSerializer();
            var obj = ser.DeserializeObject(e.WebMessageAsJson) as Dictionary<string,object>;
            if(obj == null || !obj.ContainsKey("type")) return;
            string type = Convert.ToString(obj["type"]);
            if(type == "drag") DragNative();
            else if(type == "hit" && obj.ContainsKey("rects")) {
                var list = new List<float[]>();
                var arr = obj["rects"] as object[];
                if(arr != null) {
                    foreach(var item in arr) {
                        var r = item as object[];
                        if(r != null && r.Length >= 4) {
                            list.Add(new float[] {
                                Convert.ToSingle(r[0]), Convert.ToSingle(r[1]),
                                Convert.ToSingle(r[2]), Convert.ToSingle(r[3])
                            });
                        }
                    }
                }
                lock(hitLock) { hitRects = list; }
                hitMessages++;
                if(Pet.Test && hitMessages <= 3) Log("hit message: " + list.Count + " rects");
            }
        } catch { }
    }

    void DragNative() {
        try {
            ReleaseCapture();
            SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, IntPtr.Zero);
        } catch { }
    }

    void HitTick(object sender, EventArgs e) {
        if(web == null) return;
        if(forceClickThrough) { SetClickThrough(true); return; }
        bool known;
        List<float[]> snapshot;
        lock(hitLock) { snapshot = hitRects; }
        known = snapshot.Count > 0;
        if(!known) {
            // 页面尚未上报可交互区域时不要整窗穿透，否则会“什么都点不了”
            SetClickThrough(false);
            return;
        }
        POINT p;
        if(!GetCursorPos(out p)) return;
        Point c = PointToClient(new Point(p.X,p.Y));
        bool inside = false;
        if(c.X >= 0 && c.Y >= 0 && c.X <= ClientSize.Width && c.Y <= ClientSize.Height) {
            float nx = ClientSize.Width > 0 ? (float)c.X / ClientSize.Width : 0f;
            float ny = ClientSize.Height > 0 ? (float)c.Y / ClientSize.Height : 0f;
            foreach(var r in snapshot) {
                if(nx >= r[0] && nx <= r[0] + r[2] && ny >= r[1] && ny <= r[1] + r[3]) { inside = true; break; }
            }
        }
        SetClickThrough(!inside);
    }

    void SetClickThrough(bool on) {
        if(on == clickThrough) return;
        clickThrough = on;
        int ex = GetWindowLong(Handle,GWL_EXSTYLE);
        if(on) ex |= (WS_EX_LAYERED | WS_EX_TRANSPARENT);
        else ex &= ~(WS_EX_LAYERED | WS_EX_TRANSPARENT);
        SetWindowLong(Handle,GWL_EXSTYLE,ex);
        if(on) SetLayeredWindowAttributes(Handle,0,255,LWA_ALPHA);
        SetWindowPos(Handle,IntPtr.Zero,0,0,0,0,0x0001 | 0x0002 | 0x0004 | 0x0020);
        if(Pet.Test) Log("clickThrough=" + on);
    }

    static bool PortOpen(int port) {
        try {
            using(var client = new TcpClient()) {
                var result = client.BeginConnect("127.0.0.1",port,null,null);
                if(!result.AsyncWaitHandle.WaitOne(250)) return false;
                client.EndConnect(result);
                return true;
            }
        } catch { return false; }
    }

    void Log(string text) {
        try { File.AppendAllText(Path.Combine(Pet.Home,"launcher.log"), DateTime.Now + " " + text + "\r\n"); } catch { }
    }

    void KillTree(Process p) {
        try {
            if(p == null || p.HasExited) return;
            var info = new ProcessStartInfo("taskkill.exe", "/PID " + p.Id + " /T /F");
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            Process.Start(info);
        } catch { }
    }

    void StartBackend() {
        if(PortOpen(BackendPort)) return;
        try {
            string dir = Path.GetDirectoryName(Application.ExecutablePath);
            string script = Path.Combine(dir,"backend","server.py");
            if(!File.Exists(script)) { Log("backend script missing: " + script); return; }
            string[] runners = new string[] { "pythonw.exe", "python.exe", "pyw.exe" };
            foreach(string runner in runners) {
                if(backend != null) break;
                try {
                    var info = new ProcessStartInfo(runner, "\"" + script + "\"");
                    info.WorkingDirectory = dir;
                    info.UseShellExecute = false;
                    info.CreateNoWindow = true;
                    info.EnvironmentVariables["FEIYUE_PET_PORT"] = BackendPort.ToString();
                    backend = Process.Start(info);
                    startedBackend = backend != null;
                } catch(Exception ex) { Log("start " + runner + " failed: " + ex.Message); }
            }
            for(int i=0; i<80 && !PortOpen(BackendPort); i++) System.Threading.Thread.Sleep(120);
        } catch(Exception ex) { Log("StartBackend: " + ex); }
    }

    void StartGptSoVits() {
        try {
            if(PortOpen(9880)) return;
            string dir = Path.GetDirectoryName(Application.ExecutablePath);
            string cfgPath = Path.Combine(dir,"data","config.json");
            if(!File.Exists(cfgPath)) return;
            var ser = new JavaScriptSerializer();
            var root = ser.Deserialize<Dictionary<string,object>>(File.ReadAllText(cfgPath));
            if(root == null || !root.ContainsKey("gpt_sovits")) return;
            var gs = root["gpt_sovits"] as Dictionary<string,object>;
            if(gs == null || !gs.ContainsKey("enabled")) return;
            bool enabled = false;
            try { enabled = Convert.ToBoolean(gs["enabled"]); } catch { enabled = false; }
            if(!enabled) return;
            string baseDir = Path.Combine(dir,".gpt_sovits");
            string py = Path.Combine(baseDir,"venv","Scripts","python.exe");
            string appDir = Path.Combine(baseDir,"GPT-SoVITS-main");
            string script = Path.Combine(appDir,"api_v2.py");
            string cfgFile = Path.Combine(appDir,"GPT_SoVITS","configs","tts_infer_pet.yaml");
            if(!File.Exists(py) || !File.Exists(script) || !File.Exists(cfgFile)) {
                Log("gpt-sovits files missing");
                return;
            }
            int port = 9880;
            try {
                string endpoint = gs.ContainsKey("endpoint") ? Convert.ToString(gs["endpoint"]) : "";
                if(!string.IsNullOrEmpty(endpoint)) {
                    var u = new Uri(endpoint);
                    if(u.Port > 0) port = u.Port;
                }
            } catch { }
            var info = new ProcessStartInfo(py, "\"" + script + "\" -a 127.0.0.1 -p " + port + " -c \"" + cfgFile + "\"");
            info.WorkingDirectory = appDir;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.EnvironmentVariables.Remove("DEEPSEEK_API_KEY");
            info.EnvironmentVariables["MPLCONFIGDIR"] = Path.Combine(Pet.Home,"mpl-cache");
            info.EnvironmentVariables["HF_HUB_OFFLINE"] = "1";
            info.EnvironmentVariables["TRANSFORMERS_OFFLINE"] = "1";
            gptSovits = Process.Start(info);
            startedGptSovits = gptSovits != null;
        } catch(Exception ex) { Log("StartGptSoVits: " + ex); }
    }

    void OnClosed(object sender, FormClosedEventArgs e) {
        hitTimer.Stop();
        SaveState();
        try { if(tray != null) { tray.Visible = false; tray.Dispose(); } } catch { }
        try {
            if(startedBackend) KillTree(backend);
        } catch { }
        try {
            if(startedGptSovits) KillTree(gptSovits);
        } catch { }
        try { view.Dispose(); } catch { }
        try { if(appIcon != null) appIcon.Dispose(); } catch { }
    }

    async Task WaitLoaded() {
        for(int i=0; i<200; i++) {
            string loaded = "";
            try { loaded = await web.ExecuteScriptAsync("(document.getElementById('loading')?document.getElementById('loading').hidden:false)"); } catch { }
            if(loaded == "true") return;
            await Task.Delay(150);
        }
    }

    async Task SelfTest() {
        await WaitLoaded();
        await Task.Delay(1200);
        // A local test must never submit chat history, call the LLM or play sound.
        await web.ExecuteScriptAsync(@"window.petCheck='waiting'; (async()=>{
            const state=await (await fetch('/api/health')).json();
            if(!state.ok || !window.isSecureContext || !document.getElementById('loading').hidden ||
                params.ids.length!==48 || document.getElementById('pet-ui').hidden) throw Error('ui');
            if(state.gpt_sovits_enabled) {
                const r=await fetch('/api/tts',{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({text:'你好，今天的语音测试已经完成。'})});
                const data=await r.json();
                if(!r.ok || !data.audio || data.audio.length<2048 || !atob(data.audio.slice(0,12)).startsWith('RIFF')) throw Error('tts');
            }
            window.petStatus={params:params.ids.length,key:state.llm_configured,voice:state.gpt_sovits_enabled};
            window.petCheck='ok';
        })().catch(e=>window.petCheck='failed: '+e.message)");
        string status = "";
        for(int i=0;i<420;i++) {
            await Task.Delay(500);
            status=await web.ExecuteScriptAsync("window.petCheck");
            if(status!="\"waiting\"") break;
        }
        string state = await web.ExecuteScriptAsync("window.petStatus");
        string diag = "";
        bool host = false, hostFn = false, gearInHits = false;
        int hitCount = 0;
        try {
            string raw = await web.ExecuteScriptAsync("(function(){try{var b=document.getElementById('pet-open-settings').getBoundingClientRect();return JSON.stringify({host:!!(window.chrome&&window.chrome.webview),hostFn:!!(window.chrome&&window.chrome.webview&&window.chrome.webview.postMessage),gx:(b.left+b.width/2)/innerWidth,gy:(b.top+b.height/2)/innerHeight});}catch(e){return 'ERR '+e;}})()");
            diag = raw;
            var ser = new JavaScriptSerializer();
            string inner = ser.Deserialize<string>(raw);
            var d = ser.Deserialize<Dictionary<string,object>>(inner);
            host = Convert.ToBoolean(d["host"]);
            hostFn = Convert.ToBoolean(d["hostFn"]);
            float gx = Convert.ToSingle(d["gx"]);
            float gy = Convert.ToSingle(d["gy"]);
            lock(hitLock) {
                hitCount = hitRects.Count;
                foreach(var r in hitRects) {
                    if(gx >= r[0] && gx <= r[0] + r[2] && gy >= r[1] && gy <= r[1] + r[3]) { gearInHits = true; break; }
                }
            }
        } catch(Exception ex) { diag = "ERR " + ex.Message; }
        try {
            File.WriteAllText(Pet.Report, "OFFLINE=" + status + "\r\nSTATE=" + state
                + "\r\nDIAG host=" + host + " hostFn=" + hostFn + " gearInHits=" + gearInHits
                + " hits=" + hitCount + " msgs=" + hitMessages + " clickThrough=" + clickThrough
                + "\r\nRAW=" + diag);
        } catch { }
        if(status!="\"ok\"" || !host || !hostFn || !gearInHits) Environment.ExitCode=1;
        Close();
    }

    async Task ShotTest() {
        await WaitLoaded();
        await Task.Delay(2500);
        try {
            Rectangle b = Bounds;
            using(var bmp = new Bitmap(b.Width,b.Height))
            using(var g = Graphics.FromImage(bmp)) {
                g.CopyFromScreen(b.Left,b.Top,0,0,b.Size);
                bmp.Save(Path.Combine(Pet.Home,"self-test-window.png"),ImageFormat.Png);
            }
            File.WriteAllText(Pet.Report,"SHOT " + Bounds.Width + "x" + Bounds.Height);
        } catch(Exception ex) {
            try { File.WriteAllText(Pet.Report,"SHOT ERR " + ex); } catch { }
        }
        Close();
    }
}
