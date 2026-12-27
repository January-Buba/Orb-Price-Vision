using System;
using System.IO;
using System.Drawing;
using System.Text;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;

class TradeWindow : Form {
    readonly WebView2 web = new WebView2 { Dock=DockStyle.Fill };
    readonly Button read = new Button { Dock=DockStyle.Top, Height=44, Enabled=false };
    readonly string url;
    readonly bool test, ru;
    bool busy;
    public TradeWindow(string arg, bool russian) {
        ru=russian; test=arg=="--selftest"; url=arg;
        Text="Orb Price Vision   /   "+(ru?"Торговля PoE 2":"PoE 2 trade");
        Width=1160; Height=810;
        BackColor=Color.FromArgb(21,27,42); read.ForeColor=Color.White;
        read.BackColor=Color.FromArgb(58,79,145); read.FlatStyle=FlatStyle.Flat;
        read.Font=new Font("Segoe UI",11,FontStyle.Bold);
        read.Text=ru?"Сравнить загруженные предложения с моим предметом":"Compare loaded listings with my item";
        Controls.Add(web); Controls.Add(read);
        var origin=new Label { Dock=DockStyle.Top,Height=28,ForeColor=Color.White,
            TextAlign=ContentAlignment.MiddleLeft,Text="  https://pathofexile2.com" };
        Controls.Add(origin);
        read.Click+=async (sender,e)=>await Import();
        Shown+=async (sender,e)=>{
            try {
                string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"OrbPriceVision","TradeView");
                var env=await CoreWebView2Environment.CreateAsync(null,folder);
                await web.EnsureCoreWebView2Async(env);
                var core=web.CoreWebView2;
                core.Settings.IsWebMessageEnabled=false;
                core.Settings.AreHostObjectsAllowed=false;
                core.Settings.IsPasswordAutosaveEnabled=false;
                core.Settings.IsGeneralAutofillEnabled=false;
                core.NewWindowRequested+=(o,a)=>a.Handled=true;
                core.DownloadStarting+=(o,a)=>a.Cancel=true;
                core.NavigationStarting+=(o,a)=>{
                    read.Enabled=false;
                    Uri next;
                    if(!test && (!Uri.TryCreate(a.Uri,UriKind.Absolute,out next) || next.Scheme!="https")) a.Cancel=true;
                };
                core.SourceChanged+=(o,a)=>{
                    Uri current;
                    if(!test && Uri.TryCreate(core.Source,UriKind.Absolute,out current) && current.Scheme=="https") {
                        origin.Text="  https://"+current.IdnHost;
                        read.Enabled=Allowed(core.Source);
                        read.Text=read.Enabled ? (ru?"Сравнить загруженные предложения с моим предметом":"Compare loaded listings with my item")
                            : (ru?"Вход на сайте. Сравнение доступно после перехода к объявлениям":"Sign in on the website. Comparison is available on the listings page.");
                    }
                };
                core.NavigationCompleted+=async (o,a)=>{
                    read.Enabled=a.IsSuccess && (test || Allowed(core.Source));
                    if(test) await Import();
                };
                if(test) web.NavigateToString("<div class='resultset'><div class='row'><div class='itemBox'><div class='itemHeader'><div class='name'>Ice</div><div class='typeLine'>Gold Ring</div></div><div class='explicitMod'>+95 to maximum Life</div></div><div class='price'>2 Divine Orb</div></div></div>");
                else core.Navigate(url);
            } catch {Environment.ExitCode=2; Close();}
        };
    }
    static bool Allowed(string address) {
        Uri u;
        return Uri.TryCreate(address,UriKind.Absolute,out u) && u.Scheme=="https" &&
            (u.Host=="pathofexile2.com" || u.Host=="www.pathofexile2.com") &&
            u.AbsolutePath.StartsWith("/trade/search/poe2/",StringComparison.Ordinal);
    }
    async System.Threading.Tasks.Task Import() {
        if(busy || (!test && !Allowed(web.Source.AbsoluteUri))) return;
        busy=true;
        try {
            string js=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"listings.js"));
            string data=await web.ExecuteScriptAsync(js);
            if(!test && (data=="[]" || data=="null")) {
                read.Text=ru?"Объявления не найдены. Проверьте выдачу и нажмите ещё раз":"No listings detected. Check results and retry";
                return;
            }
            if(test || Allowed(web.Source.AbsoluteUri)) Console.WriteLine(data);
            Close();
        } catch {Environment.ExitCode=3;Close();}
        finally {busy=false;}
    }
    [STAThread] static void Main(string[] args) {
        if(args.Length<1 || (args[0]!="--selftest" && !Allowed(args[0]))) {Environment.ExitCode=1;return;}
        Console.OutputEncoding=new UTF8Encoding(false);
        Application.EnableVisualStyles();
        Application.Run(new TradeWindow(args[0],args.Length>1 && args[1]=="ru"));
    }
}
