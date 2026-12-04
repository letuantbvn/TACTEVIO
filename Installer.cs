// Offline graphical per-user installer, preserving the signed PC/APK payload.
using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Windows.Forms;
[assembly: AssemblyTitle("TACTEVIO Setup")]
[assembly: AssemblyProduct("TACTEVIO")]
[assembly: AssemblyCompany("TACTEVIO")]
[assembly: AssemblyVersion("4.0.2.0")]
[assembly: AssemblyFileVersion("4.0.2.0")]
class Setup {
    internal static string DefaultPath=ResolveDefaultPath();
    static string ResolveDefaultPath(){
        string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string legacy=Path.Combine(local,"StreamDeskPro");
        return File.Exists(Path.Combine(legacy,"installed_release.json"))||File.Exists(Path.Combine(legacy,"deck.json"))?legacy:Path.Combine(local,"TACTEVIO");
    }
    static string Quote(string p) {
        if(p.IndexOf('"')>=0 || p.IndexOf('\r')>=0 || p.IndexOf('\n')>=0) throw new ArgumentException("Invalid path");
        return "\""+p.TrimEnd('\\')+"\"";
    }
    internal static string Install(string dest,string migrate,bool noShortcut,bool desktop) {
        string temp=Path.Combine(Path.GetTempPath(),"TACTEVIOSetup-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(temp);
        try {
            var allowed=new HashSet<string>(StringComparer.Ordinal){"Install_PC.ps1","Uninstall_PC.ps1","release_v402.json","release_v402.sig","TACTEVIO_PC_v4.0.2.exe","TACTEVIO_v4.0.2.apk","README.md","extensions/editing_example.sdplugin","extensions/TACTEVIO_Application_Packs_v2.6.6.json","extensions/TACTEVIO_Blender_Addon_v0.2.0.zip","extensions/TACTEVIO_Figma_DevPlugin_v0.2.0.zip","extensions/TACTEVIO_Photoshop_UXP_DevPlugin_v0.2.0.zip","extensions/TACTEVIO_SCS_Telemetry_x64.dll","extensions/TACTEVIO_VSCode_v0.2.0.vsix"};
            using(Stream resource=Assembly.GetExecutingAssembly().GetManifestResourceStream("TACTEVIO.Bundle"))
            using(ZipArchive archive=new ZipArchive(resource,ZipArchiveMode.Read)) {
                foreach(ZipArchiveEntry e in archive.Entries) {
                    if(!allowed.Remove(e.FullName)||e.Length>512L*1024*1024)throw new InvalidDataException("Unexpected installer file");
                    string target=Path.Combine(temp,e.FullName.Replace('/',Path.DirectorySeparatorChar));
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using(Stream input=e.Open())using(FileStream output=new FileStream(target,FileMode.CreateNew))input.CopyTo(output);
                }
                if(allowed.Count!=0)throw new InvalidDataException("Incomplete installer bundle");
            }
            string ps=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell","v1.0","powershell.exe");
            var info=new ProcessStartInfo(ps,"-NoProfile -NonInteractive -File "+Quote(Path.Combine(temp,"Install_PC.ps1"))+" -Destination "+Quote(Path.GetFullPath(dest))+(migrate.Length>0?" -MigrateFrom "+Quote(Path.GetFullPath(migrate)):"")+(noShortcut?" -NoShortcut":"")+(desktop?" -DesktopShortcut":""));
            info.UseShellExecute=false;info.CreateNoWindow=true;info.RedirectStandardOutput=true;info.RedirectStandardError=true;
            using(Process p=Process.Start(info)){
                var stdout=p.StandardOutput.ReadToEndAsync();var stderr=p.StandardError.ReadToEndAsync();p.WaitForExit();
                string message=stdout.Result+"\r\n"+stderr.Result;
                if(p.ExitCode!=0)throw new InvalidOperationException("Installation failed ("+p.ExitCode+").\r\n"+message);
                return message;
            }
        } finally {try{Directory.Delete(temp,true);}catch(IOException){}catch(UnauthorizedAccessException){}}
    }
    [STAThread] static int Main(string[] args) {
        bool yes=false,noShortcut=false,desktop=false,smoke=false;
        string dest=DefaultPath,migrate="";
        try {
            for(int i=0;i<args.Length;i++){
                if(args[i]=="--destination" && i+1<args.Length)dest=Path.GetFullPath(args[++i]);
                else if(args[i]=="--migrate-from" && i+1<args.Length)migrate=Path.GetFullPath(args[++i]);
                else if(args[i]=="--no-shortcut")noShortcut=true;
                else if(args[i]=="--desktop-shortcut")desktop=true;
                else if(args[i]=="--yes")yes=true;
                else if(args[i]=="--ui-smoke")smoke=true;
                else throw new ArgumentException("Usage: Setup [--destination PATH] [--migrate-from PATH] [--no-shortcut] [--desktop-shortcut] [--yes]");
            }
            if(yes){Install(dest,migrate,noShortcut,desktop&&!noShortcut);return 0;}
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            using(var form=new SetupForm(dest,migrate,noShortcut,desktop)){
                if(smoke){var timer=new Timer();timer.Interval=700;timer.Tick+=(s,e)=>{timer.Stop();form.Close();};form.Shown+=(s,e)=>timer.Start();}
                Application.Run(form);return form.Failed?1:0;
            }
        }catch(Exception ex){if(!yes)MessageBox.Show(ex.Message,"TACTEVIO Setup",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
    }
}
class SetupForm:Form {
    TextBox destination,source;CheckBox menu,desktop,launch;Button install,cancel,browse,migrate;ProgressBar progress;Label status;bool busy=false,finished=false;
    internal bool Failed=false;
    public SetupForm(string dest,string src,bool noShortcut,bool desktopShortcut) {
        Text="TACTEVIO 4.0.2 - Setup";Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);StartPosition=FormStartPosition.CenterScreen;ClientSize=new Size(660,470);MinimumSize=new Size(660,510);
        Font=new Font("Segoe UI",10);BackColor=Color.FromArgb(245,247,250);FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;MinimizeBox=false;
        var header=new Panel{Dock=DockStyle.Top,Height=100,BackColor=Color.FromArgb(27,33,43)};
        header.Controls.Add(new Label{Text="TACTEVIO",Font=new Font("Segoe UI",21,FontStyle.Bold),ForeColor=Color.White,Location=new Point(24,16),AutoSize=true});
        header.Controls.Add(new Label{Text="4.0.2  /  Windows installation",ForeColor=Color.FromArgb(130,197,255),Location=new Point(28,59),AutoSize=true});
        Controls.Add(header);
        LabelAt("Install location (current Windows user)",24,115,600);
        destination=new TextBox{Text=dest,Location=new Point(24,143),Width=493};Controls.Add(destination);
        browse=ButtonAt("Browse...",527,140,108,()=>Pick(destination));
        LabelAt("Import existing deck and pairing (optional; empty destination only)",24,185,610);
        source=new TextBox{Text=src,Location=new Point(24,213),Width=493};Controls.Add(source);
        migrate=ButtonAt("Browse...",527,210,108,()=>Pick(source));
        menu=new CheckBox{Text="Create Start Menu shortcut",Checked=!noShortcut,Location=new Point(24,255),AutoSize=true};Controls.Add(menu);
        desktop=new CheckBox{Text="Create Desktop shortcut",Checked=desktopShortcut&&!noShortcut,Location=new Point(24,285),AutoSize=true};Controls.Add(desktop);
        launch=new CheckBox{Text="Launch TACTEVIO after installation",Checked=false,Location=new Point(24,315),AutoSize=true};Controls.Add(launch);
        status=new Label{Text="Close any running Companion before installation. Existing user data is retained.",Location=new Point(24,350),Size=new Size(610,44)};Controls.Add(status);
        progress=new ProgressBar{Location=new Point(24,400),Width=610,Height=8,Visible=false};Controls.Add(progress);
        install=ButtonAt("Install",407,422,108,BeginInstall);cancel=ButtonAt("Cancel",527,422,108,()=>Close());
        install.BackColor=Color.FromArgb(130,197,255);install.FlatStyle=FlatStyle.Flat;AcceptButton=install;CancelButton=cancel;
        FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
    }
    void LabelAt(string text,int x,int y,int width){Controls.Add(new Label{Text=text,Location=new Point(x,y),Size=new Size(width,25)});}
    Button ButtonAt(string text,int x,int y,int w,Action action){var b=new Button{Text=text,Location=new Point(x,y),Size=new Size(w,32)};b.Click+=(s,e)=>action();Controls.Add(b);return b;}
    void Pick(TextBox box){using(var d=new FolderBrowserDialog()){d.Description="Choose folder";if(Directory.Exists(box.Text))d.SelectedPath=box.Text;if(d.ShowDialog(this)==DialogResult.OK)box.Text=d.SelectedPath;}}
    void BeginInstall(){
        if(finished){Close();return;}
        string dest=destination.Text.Trim(),src=source.Text.Trim();
        if(dest.Length==0){status.Text="Choose an installation folder.";return;}
        bool noShortcut=!menu.Checked,makeDesktop=desktop.Checked,open=launch.Checked;
        busy=true;Failed=false;foreach(Control c in new Control[]{destination,source,menu,desktop,launch,install,cancel,browse,migrate})c.Enabled=false;
        progress.Visible=true;progress.Style=ProgressBarStyle.Marquee;status.Text="Verifying signed release and installing...";
        var worker=new BackgroundWorker();worker.DoWork+=(s,e)=>e.Result=Setup.Install(dest,src,noShortcut,makeDesktop);
        worker.RunWorkerCompleted+=(s,e)=>{
            busy=false;progress.Style=ProgressBarStyle.Continuous;progress.Value=e.Error==null?100:0;
            if(e.Error!=null){Failed=true;status.Text="Installation did not complete. Review the error and retry.";MessageBox.Show(this,e.Error.Message,"Setup error",MessageBoxButtons.OK,MessageBoxIcon.Error);foreach(Control c in new Control[]{destination,source,menu,desktop,launch,install,cancel,browse,migrate})c.Enabled=true;return;}
            finished=true;status.Text="Installation complete. TACTEVIO is available in Windows Installed Apps.";install.Text="Finish";install.Enabled=true;cancel.Enabled=false;
            if(open)try{Process.Start(new ProcessStartInfo(Path.Combine(Path.GetFullPath(dest),"TACTEVIO_PC.exe")){WorkingDirectory=Path.GetFullPath(dest),UseShellExecute=true});}catch(Exception ex){MessageBox.Show(this,ex.Message,"Launch failed");}
        };worker.RunWorkerAsync();
    }
}
