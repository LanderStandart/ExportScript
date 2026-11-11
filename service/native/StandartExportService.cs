// Target: .NET Framework 3.5 / CLR 2.0, Windows 7 RTM. No pywin32.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace StandartExportNative {
    sealed class Ini {
        readonly Dictionary<string,string> data = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        public Ini(string file) {
            if (!File.Exists(file)) return;
            byte[] bytes = File.ReadAllBytes(file);
            string text;
            try { text = new UTF8Encoding(false,true).GetString(bytes); }
            catch (DecoderFallbackException) { text = Encoding.GetEncoding(1251).GetString(bytes); }
            string section = "";
            foreach (string raw in text.TrimStart('\uFEFF').Split('\n')) {
                string line=raw.Trim(); if (line.Length==0 || line.StartsWith("#") || line.StartsWith(";")) continue;
                if (line.StartsWith("[") && line.EndsWith("]")) { section=line.Substring(1,line.Length-2); continue; }
                int equals=line.IndexOf('='); if (equals>=0) data[section+"/"+line.Substring(0,equals).Trim()]=line.Substring(equals+1).Trim();
            }
        }
        public string Get(string section,string key,string fallback) { string value; return data.TryGetValue(section+"/"+key,out value) ? value : fallback; }
        public int Number(string section,string key,int fallback) { int n; return Int32.TryParse(Get(section,key,""),out n) ? n : fallback; }
        public bool Enabled(string section,string key,bool fallback) { string v=Get(section,key,fallback?"1":"0").ToLowerInvariant(); return v!="0" && v!="false" && v!="no" && v!="off"; }
    }

    sealed class Cron {
        readonly HashSet<int>[] fields=new HashSet<int>[5];
        public readonly string Line;
        public Cron(string line) {
            Line=line; string[] parts=line.Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
            if(parts.Length!=5) throw new FormatException("Schedule requires five fields");
            int[] low={0,0,1,1,0},high={59,23,31,12,6};
            for(int i=0;i<5;i++) fields[i]=Parse(parts[i],low[i],high[i]);
        }
        static HashSet<int> Parse(string text,int low,int high) {
            HashSet<int> result=new HashSet<int>();
            foreach(string term in text.Split(',')) {
                string[] stepParts=term.Split('/'); if(stepParts.Length>2) throw new FormatException("Invalid cron step");
                int step=stepParts.Length==2?Int32.Parse(stepParts[1]):1;
                if(step<=0) throw new FormatException("Cron step must be positive");
                int start=low,end=high;
                if(stepParts[0]!="*") {
                    string[] range=stepParts[0].Split('-'); if(range.Length>2) throw new FormatException("Invalid cron range");
                    start=Int32.Parse(range[0]); end=range.Length==2?Int32.Parse(range[1]):start;
                }
                if(start<low || end>high || start>end) throw new FormatException("Cron value outside range");
                for(int n=start;n<=end;n+=step) result.Add(n);
            }
            return result;
        }
        public bool Matches(DateTime t) { int[] v={t.Minute,t.Hour,t.Day,t.Month,((int)t.DayOfWeek+6)%7}; for(int i=0;i<5;i++) if(!fields[i].Contains(v[i])) return false; return true; }
    }

    sealed class Agent : IDisposable {
        public const string ServiceName="StandartExportScript";
        const string BaseUrl="http://service.st-n.ru:9000";
        readonly string root;
        readonly ManualResetEvent stop=new ManualResetEvent(false);
        readonly object logLock=new object();
        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        Dictionary<string,object> state;
        Ini config;
        DateTime updateChecked=DateTime.MinValue;
        Process child;
        Dictionary<string,object> identity=new Dictionary<string,object>();
        DateTime configsChecked=DateTime.MinValue;
        bool restartPending;
        public Agent(string folder) {
            root=Path.GetFullPath(folder); Directory.CreateDirectory(Path.Combine(root,"log"));
            json.MaxJsonLength=16*1024*1024; Reload(); state=ReadJson(StatePath);
            if(!File.Exists(StatePath)) {string oldState=Path.Combine(root,"log/windows_service_state.json");if(File.Exists(oldState)){state=ReadJson(oldState);Save();}}
            if(File.Exists(Path.Combine(root,"service/native/native_bridge.py"))) {
                try {string detail;if(RunInternal(Path.Combine(root,"service/native/native_bridge.py"),new string[]{root,"identity"},false,out detail)==0)identity=Map(json.DeserializeObject(detail.Trim()));}
                catch(Exception e){Log("Identity discovery failed: "+e.Message);}
            }
        }
        string StatePath { get { return Path.Combine(root,"log/native_service_state.json"); } }
        void Reload() { config=new Ini(Path.Combine(root,"config.ini")); }
        static string Text(Dictionary<string,object> d,string k,string fallback) { object v; return d.TryGetValue(k,out v)&&v!=null?Convert.ToString(v,CultureInfo.InvariantCulture):fallback; }
        static Dictionary<string,object> Map(object o) { return o as Dictionary<string,object> ?? new Dictionary<string,object>(); }
        Dictionary<string,object> ReadJson(string p) { try { return File.Exists(p)?Map(json.DeserializeObject(File.ReadAllText(p,Encoding.UTF8))):new Dictionary<string,object>(); } catch(Exception e) { Log("State read failed: "+e.Message); return new Dictionary<string,object>(); } }
        void Save() {
            string temp=StatePath+".pending"; File.WriteAllText(temp,json.Serialize(state),new UTF8Encoding(false));
            if(File.Exists(StatePath)) File.Replace(temp,StatePath,null); else File.Move(temp,StatePath);
        }
        public void Log(string message) { lock(logLock) File.AppendAllText(Path.Combine(root,"log/native_service.log"),DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" "+message+Environment.NewLine,Encoding.UTF8); }
        string Client { get { string v=config.Get("REMOTE_CONTROL","point_id",config.Get("REMOTE_CONTROL","client_id",Text(identity,"client",""))); if(v.Length==0) v=Environment.GetEnvironmentVariable("POINT_ID")??Environment.GetEnvironmentVariable("DEFAULT_POINT_ID")??""; if(v.Length==0) v=config.Get("BASE_CONF","client",Environment.MachineName); return v; } }
        string Version { get { string p=Path.Combine(root,"VERSION"); return File.Exists(p)?File.ReadAllText(p).Trim():""; } }
        Dictionary<string,object> Payload() { return new Dictionary<string,object>{{"client",Client},{"point_id",Client},{"service",ServiceName},{"version",Version}}; }
        object Request(string url, Dictionary<string,object> body) {
            HttpWebRequest req=(HttpWebRequest)WebRequest.Create(url); req.Timeout=Math.Max(1,config.Number("REMOTE_CONTROL","timeout_seconds",15))*1000; req.ReadWriteTimeout=req.Timeout;
            string key=config.Get("REMOTE_CONTROL","api_key",config.Get("UPDATER","api_key",Environment.GetEnvironmentVariable("API_KEY_MAIN")??Environment.GetEnvironmentVariable("API_KEY")??""));
            if(key.Length==0)key=Text(identity,"api_key","");
            if(key.Length>0) req.Headers["X-API-Key"]=key;
            if(body!=null) { req.Method="POST";req.ContentType="application/json; charset=utf-8";byte[] data=Encoding.UTF8.GetBytes(json.Serialize(body));req.ContentLength=data.Length;using(Stream s=req.GetRequestStream())s.Write(data,0,data.Length); }
            using(HttpWebResponse response=(HttpWebResponse)req.GetResponse()) {
                if(response.StatusCode==HttpStatusCode.NoContent) return null;
                using(StreamReader r=new StreamReader(response.GetResponseStream(),Encoding.UTF8)) { string text=r.ReadToEnd();return text.Length==0?null:json.DeserializeObject(text); }
            }
        }
        void Heartbeat(string status) {
            if(!config.Enabled("REMOTE_CONTROL","enabled",false)) return;
            try { Dictionary<string,object> p=Payload();p["status"]=status;p["hostname"]=Environment.MachineName;p["platform"]=Environment.OSVersion.ToString();p["pid"]=Process.GetCurrentProcess().Id;p["timestamp"]=(long)(DateTime.UtcNow-new DateTime(1970,1,1)).TotalSeconds; Request(config.Get("REMOTE_CONTROL","heartbeat_url",BaseUrl+"/api/export-script/heartbeat"),p); }
            catch(Exception e) { Log("Heartbeat failed: "+e.Message); }
        }
        void Ack(string id,string status,string message) { Dictionary<string,object> p=Payload();p["id"]=id;p["status"]=status;p["message"]=message;Request(config.Get("REMOTE_CONTROL","ack_url",BaseUrl+"/api/export-script/command/ack"),p); }
        public static string Quote(string value) {
            StringBuilder b=new StringBuilder("\""); int slash=0;
            foreach(char c in value) { if(c=='\\') {slash++;continue;} if(c=='"') {b.Append('\\',slash*2+1);b.Append(c);} else {b.Append('\\',slash);b.Append(c);} slash=0; }
            b.Append('\\',slash*2);b.Append('"');return b.ToString();
        }
        public string Python() {
            string configured=config.Get("SERVICE","python_executable","");
            if(configured.Length>0) { string path=Path.IsPathRooted(configured)?configured:Path.Combine(root,configured);if(File.Exists(path))return Path.GetFullPath(path);throw new FileNotFoundException("Configured Python not found",path); }
            foreach(string relative in new string[]{"python/python.exe","python/Scripts/python.exe","venv/Scripts/python.exe"}) {string p=Path.Combine(root,relative);if(File.Exists(p))return p;}
            foreach(string folder in (Environment.GetEnvironmentVariable("PATH")??"").Split(';')) {
                string clean=folder.Trim().Trim('"');if(clean.Length==0)continue;
                string p=Path.Combine(clean,"python.exe");if(File.Exists(p))return p;
            }
            throw new FileNotFoundException("Set [SERVICE] python_executable to the Python used by your exports");
        }
        int Run(string script,string[] args,out string diagnostic) {
            return RunInternal(script,args,true,out diagnostic);
        }
        int RunInternal(string script,string[] args,bool logOutput,out string diagnostic) {
            ProcessStartInfo info=new ProcessStartInfo(Python());info.WorkingDirectory=root; info.UseShellExecute=false;info.CreateNoWindow=true;info.RedirectStandardOutput=true;info.RedirectStandardError=true;
            info.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
            info.Arguments=Quote(script);foreach(string arg in args)info.Arguments+=" "+Quote(arg);
            StringBuilder tail=new StringBuilder(); object sync=new object();
            using(Process p=new Process()) {
                p.StartInfo=info;
                DataReceivedEventHandler output=delegate(object sender,DataReceivedEventArgs e){if(e.Data==null)return;if(logOutput)Log(e.Data);lock(sync){tail.AppendLine(e.Data);if(tail.Length>6000)tail.Remove(0,tail.Length-6000);}};
                p.OutputDataReceived+=output;p.ErrorDataReceived+=output; p.Start();child=p;p.BeginOutputReadLine();p.BeginErrorReadLine();
                while(!p.WaitForExit(500)) {if(stop.WaitOne(0,false)){try{p.Kill();}catch(InvalidOperationException){}break;}}
                p.WaitForExit();child=null; diagnostic=tail.ToString();return p.ExitCode;
            }
        }
        int Export(bool force,string firm,out string diagnostic) {
            List<string> args=new List<string>();if(force)args.Add("--force");if(firm.Length>0)args.Add(firm);
            Log("Starting export with "+Python());return Run(Path.Combine(root,"main.py"),args.ToArray(),out diagnostic);
        }
        bool Update() {
            if(!config.Enabled("UPDATER","enabled",true))return false;
            int interval=Math.Max(0,config.Number("UPDATER","check_interval_seconds",21600));
            if((DateTime.UtcNow-updateChecked).TotalSeconds<interval)return false;updateChecked=DateTime.UtcNow;
            try {
                Dictionary<string,object> manifest=Map(Request(config.Get("UPDATER","manifest_url",BaseUrl+"/updates/export_csv_tomail/manifest.json"),null));
                string remote=Text(manifest,"version","");System.Version a,b;
                try { a=new System.Version(remote);b=new System.Version(Version); } catch(ArgumentException) {return false;} catch(FormatException){return false;}
                string nativeState=Path.Combine(root,"log/native_package_version");if(File.Exists(nativeState)) {try{b=new System.Version(File.ReadAllText(nativeState).Trim());}catch(Exception){}}
                if(a.CompareTo(b)<=0)return false;
                string temp=Path.Combine(root,"temp/native_update");Directory.CreateDirectory(temp);
                string metadata=Path.Combine(temp,"manifest.json");File.WriteAllText(metadata,json.Serialize(manifest),Encoding.UTF8);
                string path=Text(manifest,"url",Text(manifest,"download_url",""));if(path.Length==0)throw new InvalidDataException("Missing package URL");
                Uri uri=new Uri(new Uri(config.Get("UPDATER","base_url",BaseUrl+"/")),path);
                string archive=Path.Combine(temp,"package.zip");
                HttpWebRequest download=(HttpWebRequest)WebRequest.Create(uri);download.Timeout=Math.Max(1,config.Number("UPDATER","timeout_seconds",30))*1000;download.ReadWriteTimeout=download.Timeout;
                string key=config.Get("UPDATER","api_key",config.Get("REMOTE_CONTROL","api_key",Text(identity,"api_key","")));if(key.Length>0)download.Headers["X-API-Key"]=key;
                using(WebResponse response=download.GetResponse())using(Stream input=response.GetResponseStream())using(FileStream output=File.Create(archive)) {
                    byte[] buffer=new byte[65536];int count;while((count=input.Read(buffer,0,buffer.Length))>0){if(stop.WaitOne(0,false))throw new OperationCanceledException("Service is stopping");output.Write(buffer,0,count);}
                }
                string diagnostic;int code=Run(Path.Combine(root,"service/native/native_update.py"),new string[]{root,metadata,archive,Client,config.Enabled("LEGACY_SERVICE","update_export_code",false)?"1":"0"},out diagnostic);
                if(code!=0)throw new InvalidOperationException("Update failed: "+diagnostic);
                Log("Update applied: "+remote);Reload();
                if(File.Exists(Path.Combine(root,"StandartExportService.exe.pending"))) {
                    ProcessStartInfo finish=new ProcessStartInfo(Python(),Quote(Path.Combine(root,"service/native/native_update.py"))+" --finish "+Quote(root));finish.UseShellExecute=false;finish.CreateNoWindow=true;Process.Start(finish);restartPending=true;
                }
                return true;
            } catch(Exception e) {Log("Update check failed: "+e.Message);return false;}
        }
        bool MatchesClient(Dictionary<string,object> command) {
            List<string> targets=new List<string>();
            foreach(string key in new string[]{"point_id","pointid","client_id","client","target_id","target"}) {string v=Text(command,key,"");if(v.Length>0)targets.Add(v);}
            foreach(string key in new string[]{"targets","point_ids","clients"}) {object raw;if(!command.TryGetValue(key,out raw)||raw==null)continue;if(raw is string)targets.AddRange(((string)raw).Split(','));else if(raw is IEnumerable)foreach(object v in (IEnumerable)raw)targets.Add(Convert.ToString(v));}
            if(targets.Count==0)return true;foreach(string t in targets)if(t.Trim()==Client||t.Trim()=="*")return true;return false;
        }
        bool Remote() {
            if(!config.Enabled("REMOTE_CONTROL","enabled",false))return false;
            string id="";
            try {
                Heartbeat("polling");string url=config.Get("REMOTE_CONTROL","command_url",BaseUrl+"/api/export-script/command");
                url+=(url.IndexOf('?')<0?"?":"&")+"client="+Uri.EscapeDataString(Client)+"&service="+ServiceName+"&last_command_id="+Uri.EscapeDataString(Text(state,"last_remote_command_id",""));
                object raw=Request(url,null);if(raw is object[])raw=((object[])raw).Length>0?((object[])raw)[0]:null;
                Dictionary<string,object> cmd=Map(raw);if(cmd.Count==0||!MatchesClient(cmd))return false;
                string action=Text(cmd,"command",Text(cmd,"action",Text(cmd,"type",""))).ToLowerInvariant();id=Text(cmd,"id",Text(cmd,"command_id",Text(cmd,"uuid","")));
                if(id.Length==0||id==Text(state,"last_remote_command_id",""))return false;
                string[] supported={"run_export","start_export","run","start","force_run","force_start","fetch_export_files","fetch_files","fetch_export_logs","run_sql_script","execute_sql_script"};if(Array.IndexOf(supported,action)<0) {Ack(id,"error","Unknown command: "+action);state["last_remote_command_id"]=id;Save();return true;}
                Ack(id,"started",action+" started");state["last_remote_command_id"]=id;Save();if(action!="fetch_export_logs")Update();
                if(restartPending){Ack(id,"done","Native update applied; service restart requested");return true;}
                if(action=="fetch_export_files"||action=="fetch_files"||action=="fetch_export_logs"||action=="run_sql_script"||action=="execute_sql_script") {
                    string pending=Path.Combine(root,"temp/native_command.json");Directory.CreateDirectory(Path.GetDirectoryName(pending));cmd["id"]=id;File.WriteAllText(pending,json.Serialize(cmd),Encoding.UTF8);
                    string output;int actionCode=Run(Path.Combine(root,"service/native/native_bridge.py"),new string[]{root,action,pending},out output);
                    Ack(id,actionCode==0?"done":"error",output);return true;
                }
                string detail;int code=Export(action=="force_run"||action=="force_start",Text(cmd,"firm",Text(cmd,"module",Text(cmd,"export",""))),out detail);
                Ack(id,code==0?"done":"error",code==0?"Export finished":"Export failed with code "+code+": "+detail);return true;
            } catch(Exception e) {Log("Remote command failed: "+e.Message);if(id.Length>0)try{Ack(id,"error",e.Message);}catch(Exception ack){Log("Command acknowledgement failed: "+ack.Message);}return false;}
        }
        static DateTime Moment(Dictionary<string,object> s,string key,DateTime fallback) {DateTime v;return DateTime.TryParse(Text(s,key,""),CultureInfo.InvariantCulture,DateTimeStyles.RoundtripKind,out v)?v:fallback;}
        void Schedule() {
            DateTime now=DateTime.Now;DateTime retry=Moment(state,"next_retry_at",DateTime.MinValue);
            DateTime due=DateTime.MinValue;string line="";
            if(retry!=DateTime.MinValue) {if(now<retry)return;due=Moment(state,"failed_run_at",now);line=Text(state,"failed_schedule","");int count=Int32.Parse(Text(state,"retry_count","0"))+1;int max=config.Number("SERVICE","retry_max_attempts",0);if(max>0&&count>max){state.Remove("next_retry_at");state["last_checked_at"]=now.ToString("s");Save();return;}state["retry_count"]=count;}
            else {
                string path=config.Get("SERVICE","schedule_file",Path.Combine(root,"service/export_schedule.txt"));if(!Path.IsPathRooted(path))path=Path.Combine(root,path);
                if(!File.Exists(path))return;List<Cron> schedules=new List<Cron>();
                foreach(string raw in File.ReadAllLines(path,Encoding.UTF8)) {string text=raw.Split('#')[0].Trim();if(text.Length==0)continue;try{schedules.Add(new Cron(text));}catch(Exception e){Log("Schedule skipped: "+text+": "+e.Message);}}
                DateTime cutoff=now.AddHours(-Math.Max(1,config.Number("SERVICE","catch_up_hours",24)));DateTime since=Moment(state,"last_checked_at",cutoff);if(since<cutoff||since>now)since=cutoff;
                DateTime cursor=new DateTime(since.Year,since.Month,since.Day,since.Hour,since.Minute,0).AddMinutes(1);
                for(;cursor<=now;cursor=cursor.AddMinutes(1))foreach(Cron cron in schedules)if(cron.Matches(cursor)){due=cursor;line=cron.Line;break;}
            }
            state["last_checked_at"]=now.ToString("s");
            if(due!=DateTime.MinValue) {
                try {Update();if(restartPending){state["failed_run_at"]=due.ToString("s");state["failed_schedule"]=line;state["next_retry_at"]=DateTime.Now.AddSeconds(30).ToString("s");Save();return;}string details;int code=Export(false,"",out details);if(code!=0)throw new InvalidOperationException("Export failed with code "+code+": "+details);
                    state["last_run_at"]=due.ToString("s");state["last_schedule"]=line;state.Remove("next_retry_at");state.Remove("failed_run_at");state.Remove("failed_schedule");state.Remove("retry_count");}
                catch(Exception e) {Log(e.Message);state["failed_run_at"]=due.ToString("s");state["failed_schedule"]=line;state["next_retry_at"]=DateTime.Now.AddSeconds(Math.Max(1,config.Number("SERVICE","retry_interval_seconds",900))).ToString("s");}
            }
            state["last_checked_at"]=DateTime.Now.ToString("s");Save();
        }
        void Configs() {
            if(!config.Enabled("REMOTE_CONTROL","enabled",false)||(DateTime.UtcNow-configsChecked).TotalSeconds<300)return;
            bool first=configsChecked==DateTime.MinValue;configsChecked=DateTime.UtcNow;string detail;
            if(first&&Run(Path.Combine(root,"service/native/native_bridge.py"),new string[]{root,"snapshot"},out detail)!=0)Log("Config snapshot failed: "+detail);
            if(Run(Path.Combine(root,"service/native/native_bridge.py"),new string[]{root,"configs"},out detail)!=0)Log("Config pull failed: "+detail);
            Reload();
        }
        public void Loop() {Log("Native service started; CLR "+Environment.Version);Heartbeat("started");while(!stop.WaitOne(0,false)){try{Reload();Configs();if(!Remote())Schedule();}catch(Exception e){Log(e.ToString());}int seconds=Math.Max(1,Math.Min(60,config.Number("REMOTE_CONTROL","poll_interval_seconds",60)));stop.WaitOne(seconds*1000,false);}Log("Native service stopped");}
        public int RunOnce(bool force,string firm) {string detail;int code=Export(force,firm,out detail);Console.WriteLine(detail);return code;}
        public void Stop() {stop.Set();Process p=child;if(p!=null)try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){} }
        public void Dispose() {stop.Close();}
    }
    sealed class NativeService : ServiceBase {
        Agent agent;Thread worker;
        public NativeService(){ServiceName=Agent.ServiceName;CanStop=true;CanShutdown=true;AutoLog=true;}
        protected override void OnStart(string[] args){agent=new Agent(AppDomain.CurrentDomain.BaseDirectory);worker=new Thread(agent.Loop);worker.IsBackground=true;worker.Start();}
        protected override void OnStop(){if(agent!=null)agent.Stop();if(worker!=null&&!worker.Join(20000)){RequestAdditionalTime(40000);if(!worker.Join(35000))agent.Log("Worker did not stop within shutdown timeout");}}
        protected override void OnShutdown(){OnStop();}
    }
    static class Program {
        static int Main(string[] args) {
            try {
                if(args.Length==2&&args[0]=="--set-python") {
                    string python=Path.GetFullPath(args[1]);if(!File.Exists(python))throw new FileNotFoundException("Python not found",python);
                    string file=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"config.ini");if(!File.Exists(file))throw new FileNotFoundException("Existing project config.ini is required",file);
                    byte[] raw=File.ReadAllBytes(file);Encoding encoding=new UTF8Encoding(false,true);string text;
                    try{text=encoding.GetString(raw);}catch(DecoderFallbackException){encoding=Encoding.GetEncoding(1251);text=encoding.GetString(raw);}
                    List<string> lines=new List<string>(text.Split('\n'));bool inSection=false,foundSection=false,replaced=false;int insert=-1;
                    for(int i=0;i<lines.Count;i++) {string line=lines[i].Trim().TrimStart('\uFEFF');if(line.StartsWith("[")&&line.EndsWith("]")){if(inSection&&insert<0)insert=i;inSection=String.Equals(line,"[SERVICE]",StringComparison.OrdinalIgnoreCase);if(inSection)foundSection=true;}if(inSection&&line.IndexOf('=')>=0&&String.Equals(line.Substring(0,line.IndexOf('=')).Trim(),"python_executable",StringComparison.OrdinalIgnoreCase)){lines[i]="python_executable = "+python;replaced=true;}}
                    if(!replaced){if(foundSection)lines.Insert(insert<0?lines.Count:insert,"python_executable = "+python);else{lines.Add("[SERVICE]");lines.Add("python_executable = "+python);}}
                    File.Copy(file,file+".before_native_service",true);File.WriteAllText(file,String.Join("\n",lines.ToArray()),encoding);Console.WriteLine("Service Python: "+python);return 0;
                }
                if(args.Length>0&&args[0]=="--self-test") {
                    if(!new Cron("30 13 * * 0-4").Matches(new DateTime(2026,10,5,13,30,0)))throw new Exception("Monday schedule");
                    if(new Cron("*/15 8-18 * * *").Matches(new DateTime(2026,10,5,7,30,0)))throw new Exception("Hour range");
                    if(!new Cron("*/15 8-18 * * *").Matches(new DateTime(2026,10,5,8,45,0)))throw new Exception("Step schedule");
                    bool rejected=false;try{new Cron("*/0 * * * *");}catch(FormatException){rejected=true;}if(!rejected)throw new Exception("Zero step");
                    Console.WriteLine("Native service checks OK; CLR "+Environment.Version);return 0;
                }
                if(args.Length>0&&args[0]=="--check") {using(Agent a=new Agent(AppDomain.CurrentDomain.BaseDirectory)){Console.WriteLine("Python: "+a.Python());}return 0;}
                if(args.Length>0&&args[0]=="--run-once") {using(Agent a=new Agent(AppDomain.CurrentDomain.BaseDirectory)){return a.RunOnce(Array.IndexOf(args,"--force")>=0,args.Length>1&&args[1]!="--force"?args[1]:"");}}
                if(args.Length>0&&args[0]=="--console") {using(Agent a=new Agent(AppDomain.CurrentDomain.BaseDirectory)){Console.CancelKeyPress+=delegate(object sender,ConsoleCancelEventArgs e){e.Cancel=true;a.Stop();};a.Loop();}return 0;}
                ServiceBase.Run(new NativeService());return 0;
            }catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
