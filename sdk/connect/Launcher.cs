// Backbone Connect — .NET Framework 4.5+ Windows launcher, no admin.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

static class Program {
  [STAThread] static int Main(string[] args) {
    if(args.Length==2 && (args[0]=="--verify-package" || args[0]=="--verify-install")) {
      string work=null;
      try {
        if(args[0]=="--verify-install") {
          Payload.Install(args[1]);
          if(!Payload.ValidInstalled(Payload.Target))return 1;
          Payload.Install(args[1]); // idempotence: reuse the verified directory
          return Payload.ValidInstalled(Payload.Target)?0:1;
        }
        work=Payload.NewTemporaryDirectory("v");
        Payload.ExtractVerified(args[1],work);return 0;
      }
      catch { return 1; }
      finally { if(work!=null)try{if(Directory.Exists(work))Directory.Delete(work,true);}catch{} }
    }
    bool created;
    using(var mutex=new Mutex(true,@"Local\CVNSS4.BackboneConnect",out created)) {
      if(!created) { MessageBox.Show("Backbone Connect đang chạy. Hãy mở cửa sổ đang hoạt động.","Backbone Connect"); return 0; }
      Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
      ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
      Application.Run(new ConnectForm()); return 0;
    }
  }
}

static class Payload {
  public static string Home {
    get {
      string v=Environment.GetEnvironmentVariable("BACKBONE_HOME");
      return String.IsNullOrWhiteSpace(v)?Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"CVNSS4.0","Backbone"):Path.GetFullPath(v);
    }
  }
  // The data home (BBMOD2 + compatibility cache) is not the executable home.
  // .NET Framework 4.x can reject a directory >=248 or file >=260 characters
  // even on Windows 10. Never append a release tag and a 32-character GUID
  // to the deeply nested model home. Use a short, per-user installation root
  // and equally short siblings for staging/rollback.
  const int FileBudget=250, DirectoryBudget=240;
  const int ChildLength=18; // "r-" + first 16 hex characters of archive SHA
  static readonly Lazy<string> runtimeRoot=new Lazy<string>(SelectRuntimeRoot);
  public static string RuntimeRoot { get { return runtimeRoot.Value; } }
  public static string Target { get { return Path.Combine(RuntimeRoot,"r-"+PayloadConfig.Sha.Substring(0,16)); } }
  static bool FitsBudget(string root) {
    int dirLength=root.Length+1+ChildLength;
    return dirLength+1+PayloadConfig.MaxRelativePath<=FileBudget &&
      dirLength+1+PayloadConfig.MaxRelativeDirectory<=DirectoryBudget;
  }
  static string TryRoot(string candidate) {
    try {
      if(String.IsNullOrWhiteSpace(candidate))return null;
      string root=Path.GetFullPath(candidate).TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar);
      if(root.Length<4 || !FitsBudget(root))return null;
      Directory.CreateDirectory(root);
      if((File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)return null;
      return root;
    }catch(IOException){return null;}catch(UnauthorizedAccessException){return null;}catch(ArgumentException){return null;}catch(NotSupportedException){return null;}
  }
  static string SelectRuntimeRoot() {
    string custom=Environment.GetEnvironmentVariable("BACKBONE_RUNTIME_HOME");
    if(!String.IsNullOrWhiteSpace(custom)) {
      string selected=TryRoot(custom);
      if(selected!=null)return selected;
      throw new PathTooLongException("BACKBONE_RUNTIME_HOME không ghi được hoặc quá dài. Chọn thư mục ngắn, thuộc tài khoản của bạn.");
    }
    // Per-user directories only: do not request admin or modify Windows policy.
    foreach(string folder in new[]{Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
      Environment.GetFolderPath(Environment.SpecialFolder.UserProfile)}) {
      if(String.IsNullOrWhiteSpace(folder))continue;
      string selected=TryRoot(Path.Combine(folder,"BBR"));
      if(selected!=null)return selected;
    }
    throw new PathTooLongException("Không đủ khoảng trống đường dẫn để cài runtime. Đặt BACKBONE_RUNTIME_HOME thành thư mục ngắn có quyền ghi.");
  }
  public static string NewTemporaryDirectory(string prefix) {
    return Path.Combine(RuntimeRoot,prefix+"-"+Guid.NewGuid().ToString("N").Substring(0,16));
  }
  public static string NewTemporaryArchive() {
    return Path.Combine(RuntimeRoot,"a-"+Guid.NewGuid().ToString("N").Substring(0,16)+".zip");
  }
  static string Hex(byte[] bytes){return BitConverter.ToString(bytes).Replace("-","").ToLowerInvariant();}
  static string Sha(string path){using(var s=File.OpenRead(path))using(var h=SHA256.Create())return Hex(h.ComputeHash(s));}
  static string SafePath(string root,string relative) {
    if(String.IsNullOrWhiteSpace(relative)||Path.IsPathRooted(relative)||relative.Contains(":")||relative.Contains("\\")||relative.Split('/').Any(p=>p==""||p=="."||p==".."))
      throw new InvalidDataException("Invalid package path");
    string prefix=Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
    string full=Path.GetFullPath(Path.Combine(root,relative.Replace('/',Path.DirectorySeparatorChar)));
    if(!full.StartsWith(prefix,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Package path escapes root");
    return full;
  }
  public static bool ValidInstalled(string dir) {
    try {
      string manifest=Path.Combine(dir,"FILES.sha256");
      if(!File.Exists(manifest)||Sha(manifest)!=PayloadConfig.ManifestSha)return false;
      var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      seen.Add(Path.GetFullPath(manifest));
      foreach(string line in File.ReadLines(manifest)) {
        if(line.Length<67||line.Substring(64,2)!="  ")return false;
        string path=SafePath(dir,line.Substring(66));
        if(!seen.Add(path)||!File.Exists(path)||Sha(path)!=line.Substring(0,64))return false;
      }
      return Directory.EnumerateFiles(dir,"*",SearchOption.AllDirectories).All(p=>seen.Contains(Path.GetFullPath(p)));
    }catch{return false;}
  }
  public static void ExtractVerified(string archive,string dest) {
    if(!File.Exists(archive)||new FileInfo(archive).Length!=PayloadConfig.Bytes||Sha(archive)!=PayloadConfig.Sha)
      throw new InvalidDataException("Runtime archive SHA-256 mismatch");
    Directory.CreateDirectory(dest);
    long total=0;
    using(var zip=ZipFile.OpenRead(archive)) {
      var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      foreach(var e in zip.Entries) {
        if(e.FullName.EndsWith("/"))continue;
        string path=SafePath(dest,e.FullName);
        if(!seen.Add(path))throw new InvalidDataException("Duplicate package path");
        total+=e.Length;if(total>1500000000L)throw new InvalidDataException("Package too large");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using(var input=e.Open())using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))input.CopyTo(output);
      }
    }
    if(!ValidInstalled(dest))throw new InvalidDataException("Runtime file manifest mismatch");
  }
  public static void Install(string archive) {
    if(ValidInstalled(Target))return;
    Directory.CreateDirectory(Path.GetDirectoryName(Target));
    string staging=NewTemporaryDirectory("s");
    string backup=null;
    try{
      ExtractVerified(archive,staging);
      if(Directory.Exists(Target)){backup=NewTemporaryDirectory("o");Directory.Move(Target,backup);}
      try{Directory.Move(staging,Target);}
      catch{if(backup!=null&&!Directory.Exists(Target))Directory.Move(backup,Target);throw;}
      if(backup!=null)try{Directory.Delete(backup,true);}catch{}
    }finally{try{if(Directory.Exists(staging))Directory.Delete(staging,true);}catch{}}
  }
}

class ConnectForm:Form {
  readonly Label heading=new Label(),status=new Label(),detail=new Label();
  readonly ProgressBar bar=new ProgressBar();
  readonly Button web=new Button(),local=new Button(),quit=new Button();
  Process worker; bool closing; WebClient downloader;
  public ConnectForm(){
    Text="Backbone Connect";StartPosition=FormStartPosition.CenterScreen;ClientSize=new Size(520,260);
    FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;BackColor=Color.White;Font=new Font("Segoe UI",10f);
    Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
    heading.Text="Backbone Connect";heading.Font=new Font("Segoe UI",20f,FontStyle.Bold);heading.ForeColor=Color.FromArgb(20,66,59);heading.SetBounds(22,18,475,45);
    detail.Text="Một runtime AI dùng chung · Tự kết nối Voice Studio";detail.ForeColor=Color.DimGray;detail.SetBounds(24,67,475,26);
    status.Text="Đang kiểm tra runtime...";status.SetBounds(24,103,475,42);status.AutoEllipsis=true;
    bar.SetBounds(24,150,472,14);bar.Style=ProgressBarStyle.Marquee;
    web.Text="Mở website";web.SetBounds(24,183,155,44);web.Enabled=false;
    local.Text="Mở bản nội bộ";local.SetBounds(190,183,155,44);local.Enabled=false;
    quit.Text="Thoát";quit.SetBounds(356,183,140,44);
    web.Click+=(s,e)=>Send("public");local.Click+=(s,e)=>Send("local");quit.Click+=(s,e)=>Close();
    Controls.AddRange(new Control[]{heading,detail,status,bar,web,local,quit});
    Shown+=async(s,e)=>await Boot();
    FormClosing+=(s,e)=>Shutdown();
  }
  void UI(Action a){if(closing||IsDisposed)return;try{if(InvokeRequired)BeginInvoke(a);else a();}catch(InvalidOperationException){}}
  void SetStatus(string text){UI(()=>{status.Text=text;});}
  string Translate(string message){
    if(message.StartsWith("Checking shared"))return "Đang kiểm tra model dùng chung...";
    if(message.StartsWith("Reusing"))return "Đang dùng lại model đã có trên máy...";
    if(message.StartsWith("Downloading Hybrid model "))return "Đang tải model Hybrid một lần: "+message.Substring("Downloading Hybrid model ".Length);
    if(message.StartsWith("Preparing model"))return "Đang chuẩn bị cache và nạp AI. Lần đầu có thể mất vài phút...";
    return message;
  }
  async Task Boot(){
    string temp=null;
    try{
      Directory.CreateDirectory(Payload.Home);
      if(!await Task.Run(()=>Payload.ValidInstalled(Payload.Target))){
        string adjacent=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Backbone-Connect-Runtime.zip");
        string archive=adjacent;
        if(!File.Exists(adjacent)){
          temp=Payload.NewTemporaryArchive();
          archive=temp;SetStatus("Đang tải runtime một lần (không tải lại ở lần sau)...");
          using(var wc=new WebClient()){
            downloader=wc;
            wc.Headers.Add("User-Agent","Backbone-Connect/1.0-rc.2");
            wc.DownloadProgressChanged+=(s,e)=>UI(()=>{bar.Style=ProgressBarStyle.Continuous;bar.Value=Math.Max(0,Math.Min(100,e.ProgressPercentage));});
            await wc.DownloadFileTaskAsync(new Uri(PayloadConfig.Url),archive);
            downloader=null;
          }
        }
        if(closing)return;
        bar.Style=ProgressBarStyle.Marquee;SetStatus("Đang xác minh SHA-256 và cài runtime...");
        await Task.Run(()=>Payload.Install(archive));
      }
      if(closing)return;
      SetStatus("Đang khởi động Backbone...");
      LaunchWorker();
    }catch(PathTooLongException e){
      if(!closing){bar.Style=ProgressBarStyle.Continuous;bar.Value=0;
        SetStatus("Đường dẫn cài đặt quá dài. Xem hướng dẫn trong hộp thoại.");
        MessageBox.Show(this,"Backbone không thể cài vào đường dẫn hiện tại.\r\n"+e.Message+
          "\r\n\r\nModel đã tải không bị xóa. Không cần thay đổi Registry hay quyền Administrator.",
          "Backbone Connect — lỗi đường dẫn",MessageBoxButtons.OK,MessageBoxIcon.Warning);}
    }catch(Exception e){if(!closing){bar.Style=ProgressBarStyle.Continuous;bar.Value=0;SetStatus("Lỗi: "+e.Message);}}
    finally{if(temp!=null)try{File.Delete(temp);}catch{}}
  }
  static string Quote(string p){
    var result=new StringBuilder();result.Append('"');int slashes=0;
    foreach(char c in p){
      if(c=='\\'){slashes++;continue;}
      if(c=='"'){result.Append('\\',slashes*2+1);result.Append('"');slashes=0;continue;}
      result.Append('\\',slashes);slashes=0;result.Append(c);
    }
    result.Append('\\',slashes*2);result.Append('"');return result.ToString();
  }
  void LaunchWorker(){
    var start=new ProcessStartInfo();
    start.FileName=Path.Combine(Payload.Target,"runtime","python.exe");
    start.WorkingDirectory=Payload.Target;
    start.Arguments="-B "+Quote(Path.Combine(Payload.Target,"sdk","connect","connect.py"))+" --home "+Quote(Payload.Home);
    string model=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Backbone-Hybrid.bbm");
    if(File.Exists(model))start.Arguments+=" --offline --model "+Quote(model);
    start.UseShellExecute=false;start.CreateNoWindow=true;start.RedirectStandardInput=true;start.RedirectStandardOutput=true;start.RedirectStandardError=true;
    start.StandardOutputEncoding=Encoding.UTF8;start.StandardErrorEncoding=Encoding.UTF8;
    start.EnvironmentVariables["OPENBLAS_NUM_THREADS"]="1";start.EnvironmentVariables["OMP_NUM_THREADS"]="2";
    start.EnvironmentVariables["HF_HUB_OFFLINE"]="1";start.EnvironmentVariables["TRANSFORMERS_OFFLINE"]="1";
    worker=new Process();worker.StartInfo=start;worker.EnableRaisingEvents=true;
    worker.OutputDataReceived+=(s,e)=>{
      if(e.Data==null||!e.Data.StartsWith("BB:"))return;
      if(e.Data.StartsWith("BB:STATUS:"))SetStatus(Translate(e.Data.Substring(10)));
      else if(e.Data.StartsWith("BB:READY:"))UI(()=>{status.Text="Đã sẵn sàng · Website sẽ mở tự động";bar.Style=ProgressBarStyle.Continuous;bar.Value=100;web.Enabled=local.Enabled=true;});
      else if(e.Data.StartsWith("BB:ERROR:"))SetStatus("Lỗi: "+e.Data.Substring(9));
    };
    worker.ErrorDataReceived+=(s,e)=>{}; // drain stderr; avoid logging user text or credentials
    worker.Exited+=(s,e)=>UI(()=>{web.Enabled=local.Enabled=false;bar.Style=ProgressBarStyle.Continuous;if(!status.Text.StartsWith("Lỗi:"))status.Text="Runtime đã dừng. Hãy mở lại Backbone Connect.";});
    if(!worker.Start())throw new InvalidOperationException("Cannot start embedded runtime.");
    worker.BeginOutputReadLine();worker.BeginErrorReadLine();
  }
  void Send(string command){try{if(worker!=null&&!worker.HasExited){worker.StandardInput.WriteLine(command);worker.StandardInput.Flush();}}catch{SetStatus("Runtime đã dừng. Hãy mở lại Backbone Connect.");}}
  void Shutdown(){
    closing=true;try{if(downloader!=null)downloader.CancelAsync();}catch{}
    try{if(worker!=null&&!worker.HasExited){worker.StandardInput.WriteLine("stop");worker.StandardInput.Flush();if(!worker.WaitForExit(1500))worker.Kill();}}catch{}
  }
}
