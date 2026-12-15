using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using System.Xml.Linq;

[assembly: AssemblyVersion("2.0.2.0")]
[assembly: AssemblyProduct("VWX FAILS")]
class Setup {
    const string Title = "VWX FAILS 2.0.2";
    const string Prefix = "net.vectorworks.workspaceitem.";
    const string Menu = Prefix + "menu.E228D305-90A8-4B64-A568-E16F345D4323";
    readonly string root, plugins, backups;
    public readonly List<string> keys = new List<string>();
    readonly Dictionary<string,byte[]> files = new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
    public Setup(string folder) {
        root = Path.GetFullPath(folder);
        plugins = Path.Combine(root, "Plug-ins");
        backups = Path.Combine(root, "VWX FAILS Backups");
        using (var zip = new ZipArchive(typeof(Setup).Assembly.GetManifestResourceStream("payload"))) {
            foreach (var item in zip.Entries) {
                using (var buffer = new MemoryStream()) {
                    using (var input = item.Open()) input.CopyTo(buffer);
                    var data = buffer.ToArray();
                    string name = Identity(data);
                    if (String.IsNullOrEmpty(name) || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
                        !name.StartsWith((keys.Count == 10 ? "99" : (keys.Count+1).ToString()) + (keys.Count == 10 ? "_" : " ")))
                        throw new InvalidDataException(item.Name);
                    if (Hash(data).Replace("-","").ToLowerInvariant()!=item.FullName.Split('/')[0])
                        throw new InvalidDataException("Damaged installer. Download again from GitHub.");
                    files.Add(name, data);
                    keys.Add(Prefix + "menuitem." + Regex.Replace(name, @"[^a-zA-Z0-9_]", m => "_x" + ((int)m.Value[0]).ToString("x2")));
                }
            }
        }
        if (keys.Count != 11) throw new InvalidDataException("Incomplete package.");
    }
    static string Identity(byte[] b) {
        return b.Length >= 70 && Encoding.ASCII.GetString(b,0,4) == "MCVS" && b[6] <= 63
            ? Encoding.ASCII.GetString(b,7,b[6]) : "";
    }
    public byte[] Patch(byte[] source) {
        var doc = XDocument.Load(new MemoryStream(source),LoadOptions.PreserveWhitespace);
        var menus = doc.Root.Elements("Menus").Single();
        var bar = doc.Root.Elements("MenuBar").Single();
        var defs = doc.Root.Elements("MenuItems").Single();
        if (!bar.HasElements || !defs.HasElements) throw new InvalidDataException("Unsupported workspace.");
        var menu = menus.Elements().SingleOrDefault(e => String.Equals((string)e.Element("DisplayName"),"VWX FAILS",StringComparison.OrdinalIgnoreCase));
        if (menu == null) {
            if (menus.Element(Menu)!=null) throw new InvalidDataException("Menu ID conflict.");
            menu = new XElement(Menu,new XElement("DisplayName","VWX FAILS"),new XElement("ResourceManagerID",0),new XElement("MenuItems"));
            menus.Add(menu);
        }
        menu.Element("DisplayName").Value = "VWX FAILS";
        var list = menu.Elements("MenuItems").Single();
        var refs = bar.Elements(menu.Name).ToList();
        foreach (var duplicate in refs.Skip(1)) duplicate.Remove();
        if (refs.Count == 0) {
            var marker = bar.Element(Prefix+"menu.New");
            if (marker == null) bar.Add(new XElement(menu.Name));
            else marker.AddBeforeSelf(new XElement(menu.Name));
        }
        var ids = new HashSet<int>(defs.Descendants("ResourceManagerID").Select(e => (int)e));
        int next = Math.Max(200, ids.Where(i => i < 2000).DefaultIfEmpty(199).Max()+1);
        var ordered = new List<XElement>();
        foreach (string key in keys) {
            string universal = key.Substring((Prefix+"menuitem.").Length);
            var def = defs.Elements(key).SingleOrDefault();
            if (def == null) {
                while (ids.Contains(next) || next==2000 || next==2001) next++;
                defs.Add(new XElement(key,new XElement("ResourceManagerID",next++),new XElement("UniversalName",universal)));
            } else if ((string)def.Element("UniversalName") != universal)
                throw new InvalidDataException("Unexpected command definition: " + universal);
            var existing = menus.Elements().Elements("MenuItems").Elements(key).ToList();
            ordered.Add(existing.FirstOrDefault() ?? new XElement(key));
            foreach (var e in existing) e.Remove();
        }
        list.AddFirst(ordered);
        using (var output = new MemoryStream()) {
            var settings = new System.Xml.XmlWriterSettings { Encoding = new UTF8Encoding(false), NewLineHandling = System.Xml.NewLineHandling.Entitize };
            using (var writer = System.Xml.XmlWriter.Create(output,settings)) doc.Save(writer);
            var result = output.ToArray();
            XDocument.Load(new MemoryStream(result));
            return result;
        }
    }
    // Do not follow junctions into another plug-in library.
    static IEnumerable<string> Scan(string dir) {
        if ((File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Check linked plug-in folder before installing: " + dir);
        foreach (var f in Directory.GetFiles(dir,"*.vsm")) yield return f;
        foreach (var sub in Directory.GetDirectories(dir))
            foreach (var f in Scan(sub)) yield return f;
    }
    public void Install(string workspace) {
        var changes = new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
        var target = Path.Combine(root,"Workspaces",Path.GetFileName(workspace));
        changes[target] = Patch(File.ReadAllBytes(File.Exists(target) ? target : workspace));
        if (Directory.Exists(plugins)) foreach (string path in Scan(plugins)) {
            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint)!=0) throw new IOException("Linked file: "+path);
            string name;
            using (var r = new BinaryReader(File.OpenRead(path))) name = Identity(r.ReadBytes(70));
            if (files.ContainsKey(name)) changes[path] = null;
        }
        foreach (var pair in files) {
            var path = Path.Combine(plugins,pair.Key+".vsm");
            if (File.Exists(path) && !changes.ContainsKey(path)) throw new IOException("Unrecognized file: "+path);
            changes[path] = pair.Value;
        }
        Apply(changes);
    }
    static string Hash(byte[] bytes) {
        if (bytes == null) return "-";
        using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(bytes));
    }
    static byte[] Read(string path) { return File.Exists(path) ? File.ReadAllBytes(path) : null; }
    static void Write(string path, byte[] bytes) {
        if (bytes == null) { File.Delete(path); return; }
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        string temp = Path.Combine(Path.GetDirectoryName(path),Path.GetRandomFileName()+".tmp");
        try {
            File.WriteAllBytes(temp,bytes);
            if (File.Exists(path)) File.Replace(temp,path,null);
            else File.Move(temp,path);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }
    public string Latest() {
        return Directory.Exists(backups) ? Directory.GetDirectories(backups).Where(d =>
            File.Exists(Path.Combine(d,"pending.xml"))).OrderByDescending(d=>d).FirstOrDefault() : null;
    }
    public void Rollback(bool allowChanged) {
        var dir = Latest();
        if (dir == null) throw new IOException("No backup available.");
        var undo = new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
        foreach (var row in XDocument.Load(Path.Combine(dir,"pending.xml")).Root.Elements()) {
            string rel = (string)row.Attribute("path");
            string path = Path.GetFullPath(Path.Combine(root,rel));
            if (!(path.StartsWith(plugins+"\\",StringComparison.OrdinalIgnoreCase) && path.EndsWith(".vsm",StringComparison.OrdinalIgnoreCase)) &&
                !(Path.GetDirectoryName(path)==Path.Combine(root,"Workspaces") && path.EndsWith(".vww",StringComparison.OrdinalIgnoreCase)))
                throw new InvalidDataException("Invalid backup destination.");
            var old = Read(Path.Combine(dir,undo.Count+".bak"));
            if (Hash(old)!=(string)row.Attribute("before")) throw new IOException("Damaged backup: "+dir);
            var current = Hash(Read(path));
            if (!allowChanged && current!=(string)row.Attribute("after") && current!=Hash(old))
                throw new InvalidOperationException("Files have changed since installation. Restore the snapshot anyway? Later edits will be archived in a recovery folder.");
            undo.Add(path,old);
        }
        Apply(undo,true);
        File.Move(Path.Combine(dir,"pending.xml"),Path.Combine(dir,"restored.xml"));
    }
    public Action<int> BeforeWrite = null;
    void Apply(Dictionary<string,byte[]> changes,bool restoring=false) {
        var before = new Dictionary<string,byte[]>();
        var journal = new XElement("backup");
        var dir = Path.Combine(backups,DateTime.Now.ToString("yyyyMMdd-HHmmss-fffffff")+"-"+Guid.NewGuid().ToString("N").Substring(0,6));
        foreach (var pair in changes) {
            var old = Read(pair.Key);
            if (Hash(old)==Hash(pair.Value)) continue;
            Directory.CreateDirectory(dir);
            if (old!=null) File.WriteAllBytes(Path.Combine(dir,before.Count+".bak"),old);
            before.Add(pair.Key,old);
            journal.Add(new XElement("file",new XAttribute("path",pair.Key.Substring(root.Length+1)),
                new XAttribute("before",Hash(old)),new XAttribute("after",Hash(pair.Value))));
        }
        if (before.Count==0) return;
        var log = Path.Combine(dir,restoring ? "recovery.xml" : "pending.xml");
        journal.Save(log);
        var written = new Stack<string>();
        try {
            foreach (var path in before.Keys) {
                if (BeforeWrite!=null) BeforeWrite(written.Count);
                if (Hash(Read(path))!=Hash(before[path])) throw new IOException("File changed: "+path);
                Write(path,changes[path]);
                written.Push(path);
                if (Hash(Read(path))!=Hash(changes[path])) throw new IOException("Verification failed: "+path);
            }
        } catch {
            bool failed=false;
            foreach (var path in written) try { Write(path,before[path]); } catch { failed=true; }
            if (failed) throw new IOException("Incomplete restore. Keep Vectorworks closed and check "+dir);
            File.Move(log,Path.Combine(dir,"aborted.xml"));
            throw;
        }
    }
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        bool first;
        using (var guard = new Mutex(true,"VWXFails2027Installer",out first)) {
            try {
                if (!first) throw new IOException("Setup is already open.");
                var root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),@"Nemetschek\Vectorworks\2027");
                if (!Directory.Exists(root)) throw new IOException("Start Vectorworks 2027 once, then close it before installing.");
                var setup = new Setup(root);
                var choices = new SortedDictionary<string,string>(StringComparer.OrdinalIgnoreCase);
                foreach (var dir in new[]{Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),@"Vectorworks 2027\Workspaces"),Path.Combine(root,"Workspaces")})
                    if (Directory.Exists(dir)) foreach (string p in Directory.GetFiles(dir,"*.vww")) choices[Path.GetFileNameWithoutExtension(p)] = p;
                using (var form = new Form {Text=Title,Font=new Font("Segoe UI",10),ClientSize=new Size(510,260),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,AutoScaleMode=AutoScaleMode.Dpi}) {
                    var picker = new ComboBox {Left=22,Top=85,Width=462,DropDownStyle=ComboBoxStyle.DropDownList};
                    picker.Items.AddRange(choices.Keys.ToArray());
                    picker.SelectedIndex=choices.ContainsKey("Spotlight") ? picker.FindStringExact("Spotlight") : picker.Items.Count-1;
                    var install = new Button {Left=302,Top=198,Width=182,Height=38,Text="Install 11 commands",Enabled=choices.Count>0};
                    var undo = new Button {Left=22,Top=198,Width=222,Height=38,Text="Roll back last install",Enabled=setup.Latest()!=null};
                    form.Controls.AddRange(new Control[]{new Label {Left=22,Top=16,Width=470,Height=63,Text="Vectorworks 2027   /   Windows\r\nClose Vectorworks and choose the workspace you use."},picker,
                        new Label {Left=22,Top=126,Width=465,Height=66,Text="Moves existing commands to VWX FAILS and updates this user's plug-ins. Backups are automatic. Rollback applies to the latest install across all workspaces."},install,undo});
                    form.AcceptButton=install;
                    EventHandler run = delegate(object sender,EventArgs args) {
                        try {
                            if (Process.GetProcessesByName("Vectorworks2027").Length>0 || Process.GetProcessesByName("Vectorworks").Length>0)
                                throw new IOException("Quit Vectorworks before continuing.");
                            if (sender==install) setup.Install(choices[picker.Text]);
                            else {
                                if (MessageBox.Show("Restore the last installation backup?\r\n"+setup.Latest(),Title,MessageBoxButtons.YesNo)!=DialogResult.Yes) return;
                                try { setup.Rollback(false); }
                                catch (InvalidOperationException ex) {
                                    if (MessageBox.Show(ex.Message,Title,MessageBoxButtons.YesNo)!=DialogResult.Yes) return;
                                    setup.Rollback(true);
                                }
                            }
                            MessageBox.Show(sender==install ? "Installed. Open Vectorworks and select the "+picker.Text+" workspace under Tools > Workspaces." : "Backup restored.",Title);
                            form.Close();
                        } catch (Exception e) { MessageBox.Show(e.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Error); }
                    };
                    install.Click+=run;
                    undo.Click+=run;
                    Application.Run(form);
                }
            } catch (Exception e) { MessageBox.Show(e.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Error); }
        }
    }
}
