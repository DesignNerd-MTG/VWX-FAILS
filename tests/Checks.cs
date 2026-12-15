using System;
using System.IO;
using System.Linq;
using System.Xml.Linq;
class Checks {
    static void Expect(bool ok,string msg) { if (!ok) throw new Exception(msg); }
    static void Main() {
        var dir=Directory.CreateDirectory(Path.Combine(Environment.CurrentDirectory,Guid.NewGuid().ToString("N").Substring(0,10))).FullName;
        try {
            var root=Path.Combine(dir,"profile");
            var s=new Setup(root);
            var input=Path.Combine(dir,"Example.vww");
            var output=Path.Combine(root,"Workspaces","Example.vww");
            var plugins=Path.Combine(root,"Plug-ins");
            File.WriteAllText(input,"<Workspace><Menus><Old><MenuItems><Other/><"+s.keys[0]+"/></MenuItems></Old></Menus><MenuBar><Old/></MenuBar><MenuItems><"+s.keys[0]+"><UniversalName>1_x20RESOURCE_x20AUDITOR</UniversalName><ResourceManagerID>300</ResourceManagerID><Shortcut>Q</Shortcut></"+s.keys[0]+"></MenuItems></Workspace>");
            s.BeforeWrite=i=>{if(i==5) throw new IOException("test failure");};
            try { s.Install(input); throw new Exception("injection missed"); } catch(IOException e) { Expect(e.Message=="test failure",e.Message); }
            Expect(!File.Exists(output) && Directory.GetFiles(plugins).Length==0 && s.Latest()==null,"partial installation");
            s.BeforeWrite=null;
            s.Install(input);
            var backup=s.Latest();
            var original=File.ReadAllBytes(output);
            Expect(XDocument.Load(output).Descendants("Shortcut").Single().Value=="Q","shortcut");
            s.Install(input);
            Expect(backup==s.Latest(),"repeat changed files");
            var current=Directory.GetFiles(plugins).First();
            var older=Path.Combine(plugins,"previous version.vsm");
            File.Move(current,older);
            File.AppendAllText(older,"old");
            s.Install(output);
            Expect(Directory.GetFiles(plugins).Length==11 && !File.Exists(older),"upgrade");
            s.Rollback(false);
            Expect(File.Exists(older) && !File.Exists(current),"old plugin");
            s.Install(input);
            File.AppendAllText(output," ");
            s.Rollback(false);
            try { s.Rollback(false); throw new Exception("missed drift"); } catch (InvalidOperationException) {}
            s.Rollback(true);
            Expect(!File.Exists(output) && File.Exists(input),"restore");
            Console.WriteLine("Install, failure recovery, shortcut, repeat, upgrade and rollback passed.");
            int count=0;
            foreach(var basePath in new[]{@"%ProgramFiles%\Vectorworks 2027\Workspaces",@"%AppData%\Nemetschek\Vectorworks\2027\Workspaces"}) {
                string folder=Environment.ExpandEnvironmentVariables(basePath);
                if(!Directory.Exists(folder)) continue;
                foreach(var path in Directory.GetFiles(folder,"*.vww")) {
                    var src=File.ReadAllBytes(path);
                    var result=s.Patch(src);
                    Expect(s.Patch(result).SequenceEqual(result),"repeat "+path);
                    var x=XDocument.Load(new MemoryStream(result)).Root;
                    var menu=x.Element("Menus").Elements().Single(e=>(string)e.Element("DisplayName")=="VWX FAILS");
                    Expect(x.Element("MenuBar").Elements(menu.Name).Count()==1,"bar");
                    Expect(menu.Element("MenuItems").Elements().Take(11).Select(e=>e.Name.LocalName).SequenceEqual(s.keys),"order");
                    foreach(var key in s.keys) Expect(x.Element("MenuItems").Elements(key).Count()==1 && x.Element("Menus").Descendants(key).Count()==1,"duplicate");
                    foreach(var node in XDocument.Load(new MemoryStream(src)).Root.Elements())
                        if(!new[]{"Menus","MenuItems","MenuBar"}.Contains(node.Name.LocalName))
                            Expect(XNode.DeepEquals(node,x.Element(node.Name)),"other settings "+node.Name);
                    count++;
                }
            }
            Console.WriteLine("Native workspace files checked in memory: "+count);
        } finally { Directory.Delete(dir,true); }
    }
}
