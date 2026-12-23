// The panel by the clock. It only draws and passes clicks on: what is true and what a click does is in ../bridge.py.
// Written for the compiler that comes with Windows (C# 5), so building it needs nothing installed.
//
//   "Second brain.exe"                    the icon by the clock, and the panel open
//   "Second brain.exe" --quiet            only the icon (this is how it starts with Windows)
//   "Second brain.exe" --quit             close the one that runs (build.ps1 does this first)
//   "Second brain.exe" --brain FOLDER     for a practice brain
//   "Second brain.exe" --shot IN.json OUT.png light|dark      draw the panel to a file and stop (for checking its look)
//   --stay                                do not close when another window gets the focus (for checking)
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Microsoft.Win32;
using Drawing = System.Drawing;
using Forms = System.Windows.Forms;

[assembly: AssemblyTitle("Second brain")]
[assembly: AssemblyProduct("Second brain")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        string brain = null, shot = null, png = null, look = null;
        bool quiet = false, stay = false, quit = false;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--brain" && i + 1 < args.Length) brain = args[++i];
            else if (args[i] == "--quiet") quiet = true;
            else if (args[i] == "--stay") stay = true;
            else if (args[i] == "--quit") quit = true;
            else if (args[i] == "--shot" && i + 3 < args.Length) { shot = args[++i]; png = args[++i]; look = args[++i]; }
        }
        if (shot != null) { new Panel(null, true).Draw(File.ReadAllText(shot, Encoding.UTF8), png, look == "dark"); return 0; }

        // the folder is in the name: two brains on one computer have two panels, and neither closes the other
        string mark = "SecondBrainPanel-" + (brain ?? AppDomain.CurrentDomain.BaseDirectory).ToLowerInvariant().Replace('\\', '/').Replace(':', '_');
        bool first;
        using (var ring = new EventWaitHandle(false, EventResetMode.AutoReset, mark, out first))
        using (var bye = new EventWaitHandle(false, EventResetMode.AutoReset, mark + "-quit"))
        {
            if (!first) { (quit ? bye : ring).Set(); return 0; } // it runs already: show that one, or close it
            if (quit) return 0;
            var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            var panel = new Panel(brain, stay);
            app.DispatcherUnhandledException += delegate(object s, DispatcherUnhandledExceptionEventArgs e) { panel.Say(e.Exception.Message); e.Handled = true; };
            ThreadPool.RegisterWaitForSingleObject(ring, delegate { app.Dispatcher.BeginInvoke(new Action(panel.Show)); }, null, -1, false);
            ThreadPool.RegisterWaitForSingleObject(bye, delegate { app.Dispatcher.BeginInvoke(new Action(app.Shutdown)); }, null, -1, true);
            panel.Begin(!quiet);
            app.Run();
            panel.End();
        }
        return 0;
    }
}

class Panel
{
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run", RunName = "Second brain panel";
    static readonly Dictionary<string, string> Glyphs = new Dictionary<string, string> { { "brain", "\uE977" }, { "phone", "\uE8EA" }, { "backup", "\uE753" }, { "tailscale", "\uE8D7" } };

    readonly string home = AppDomain.CurrentDomain.BaseDirectory, brain;
    readonly bool stay;
    readonly Window window;
    readonly StackPanel rows;
    readonly TextBlock said;
    readonly Button open;
    readonly DispatcherTimer timer = new DispatcherTimer();
    Forms.NotifyIcon icon;
    IntPtr drawn = IntPtr.Zero;
    string last = "", tone = "", busy;
    bool choosing, looking, opening;
    DateTime hidden = DateTime.MinValue;

    public Panel(string brain, bool stay)
    {
        this.brain = brain; this.stay = stay;
        window = (Window)XamlReader.Load(Part("Panel.xaml"));
        rows = (StackPanel)window.FindName("rows"); said = (TextBlock)window.FindName("said"); open = (Button)window.FindName("open");
        open.Click += async delegate { if (await Open()) Hide(); };
        Colours(Dark());
    }

    static Stream Part(string name) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(name); }

    // ------------------------------------------------------------ living by the clock
    public void Begin(bool show)
    {
        window.SourceInitialized += delegate
        {
            IntPtr h = new WindowInteropHelper(window).Handle; int round = 2;
            DwmSetWindowAttribute(h, 33, ref round, 4);         // Windows 11's own round corners and shadow
            SetWindowLong(h, -20, GetWindowLong(h, -20) | 0x80); // not in Alt+Tab
        };
        window.SizeChanged += delegate { Place(); };
        window.Closing += delegate(object s, CancelEventArgs e) { e.Cancel = true; Hide(); };
        window.Deactivated += delegate { if (!stay) Hide(); };
        window.PreviewKeyDown += delegate(object s, KeyEventArgs e)
        {
            if (e.Key != Key.Escape) return;
            e.Handled = true;
            if (choosing) { choosing = false; Fill(); } else Hide();
        };
        icon = new Forms.NotifyIcon { Text = "Second brain" };
        Mark("ok"); icon.Visible = true;
        icon.MouseUp += delegate(object s, Forms.MouseEventArgs e)
        {
            // the click that closes the panel is also a click on the icon: then it stays closed
            if (e.Button == Forms.MouseButtons.Left) { if (window.IsVisible) Hide(); else if ((DateTime.Now - hidden).TotalMilliseconds > 250) Show(); }
        };
        var menu = new Forms.ContextMenuStrip();
        menu.Items.Add("Open second brain", null, async delegate { await Open(); });
        var always = new Forms.ToolStripMenuItem("Start with Windows");
        always.Click += delegate { Always(!IsAlways()); };
        menu.Items.Add(always);
        menu.Items.Add(new Forms.ToolStripSeparator());
        menu.Items.Add("Close this panel (your brain stays on)", null, delegate { Application.Current.Shutdown(); });
        menu.Opening += delegate { always.Checked = IsAlways(); };
        icon.ContextMenuStrip = menu;
        timer.Tick += async delegate { await Look(); };
        Pace();
        timer.Start();
        if (show) Show(); else { var _ = Look(); }
    }

    public void End()
    {
        icon.Visible = false; icon.Dispose();
        if (drawn != IntPtr.Zero) DestroyIcon(drawn);
    }

    void Pace() { timer.Interval = TimeSpan.FromSeconds(window.IsVisible ? 5 : 180); }

    public void Show()
    {
        if (!window.IsVisible)
        {
            Colours(Dark()); choosing = false; Say(null);
            if (last == "") Wait(); else Fill();
            window.Show();
            Place();
            Rise();
        }
        window.Activate(); SetForegroundWindow(new WindowInteropHelper(window).Handle);
        Pace();
        var _ = Look();
    }

    void Hide() { if (!window.IsVisible) return; hidden = DateTime.Now; window.Hide(); Pace(); }

    void Place()
    {
        Rect w = SystemParameters.WorkArea;
        window.Left = w.Right - window.ActualWidth - 12; window.Top = w.Bottom - window.ActualHeight - 12;
    }

    void Rise()
    {
        if (!SystemParameters.ClientAreaAnimation) return;      // less movement, set in Windows
        var inside = (FrameworkElement)window.FindName("inside");
        var move = new TranslateTransform(); inside.RenderTransform = move;
        var ease = new QuinticEase { EasingMode = EasingMode.EaseOut }; var time = new Duration(TimeSpan.FromMilliseconds(180));
        move.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(10, 0, time) { EasingFunction = ease });
        inside.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0, 1, time) { EasingFunction = ease });
    }

    // ------------------------------------------------------------ asking and telling
    async Task Look()
    {
        if (looking || busy != null) return;
        looking = true;
        try { Take(await Ask("status")); }
        finally { looking = false; }
    }

    void Take(string answer)
    {
        if (busy != null) return;                               // a look from before the click: the click's own look comes
        var d = Read(answer);
        if (!True(d, "ok"))
            answer = new JavaScriptSerializer().Serialize(new { ok = true, tone = "warn", tip = "Can’t look at your brain", rows = new[] {
                new { id = "brain", tone = "warn", text = "Can’t look at your brain", sub = Text(d, "why") ?? "No answer", label = (string)null, @do = (string)null } } });
        d = Read(answer);
        if (icon != null)
        {
            Mark(Text(d, "tone"));
            string tip = Text(d, "tip") ?? "Second brain";
            icon.Text = tip.Length > 63 ? tip.Substring(0, 60) + "..." : tip;
        }
        if (answer == last) return;
        last = answer;
        Fill();
    }

    async Task<bool> Do(string what, string row)
    {
        if (busy != null) return false;
        busy = row; choosing = false; Say(null); Fill();
        string why = null;
        try
        {
            var d = Read(await Ask(what));
            if (!True(d, "ok")) why = Text(d, "why") ?? "That did not work";
        }
        finally { busy = null; }
        Fill();
        if (why != null) Show(why);
        await Look();
        return why == null;
    }

    // Not held up by a backup or the phone; only by the brain itself being started or stopped.
    async Task<bool> Open()
    {
        if (opening || busy == "brain") return false;
        opening = true; Say(null); Fill();
        string why = null;
        try { var d = Read(await Ask("open")); if (!True(d, "ok")) why = Text(d, "why") ?? "Your brain did not open"; }
        finally { opening = false; Fill(); }
        if (why != null) Show(why);
        return why == null;
    }

    void Show(string why) { Show(); Say(why); }

    async Task<string> Ask(string what)
    {
        string file = Path.Combine(home, "bridge.py"), python = Python();
        var start = new ProcessStartInfo(python, (python == "py" ? "-3 " : "") + "-B \"" + file + "\" " + (brain == null ? "" : "--brain \"" + brain.TrimEnd('\\') + "\" ") + what)
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, StandardOutputEncoding = Encoding.UTF8, WorkingDirectory = home };
        try
        {
            using (var p = Process.Start(start))
            {
                if (what == "status") try { p.PriorityClass = ProcessPriorityClass.BelowNormal; } catch (InvalidOperationException) { } catch (Win32Exception) { }
                return (await p.StandardOutput.ReadToEndAsync()).Trim();     // a look never gets in the way of a game
            }
        }
        catch (Win32Exception) { return "{\"ok\": false, \"why\": \"Python was not found on this computer\"}"; }
    }

    string Python()
    {
        try
        {
            string known = Text(Read(File.ReadAllText(Path.Combine(home, "client.json"), Encoding.UTF8)), "python");
            if (known != null && File.Exists(known)) return known;
        }
        catch (IOException) { }
        return "py";
    }

    static Dictionary<string, object> Read(string json)
    {
        try { return new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json) ?? new Dictionary<string, object>(); }
        catch (ArgumentException) { return new Dictionary<string, object>(); }
        catch (InvalidOperationException) { return new Dictionary<string, object>(); }
    }

    static string Text(Dictionary<string, object> d, string key) { object v; return d.TryGetValue(key, out v) ? v as string : null; }
    static bool True(Dictionary<string, object> d, string key) { object v; return d.TryGetValue(key, out v) && v is bool && (bool)v; }

    // ------------------------------------------------------------ drawing
    public void Say(string words)
    {
        said.Text = words ?? ""; said.Visibility = words == null ? Visibility.Collapsed : Visibility.Visible;
    }

    void Wait()
    {
        rows.Children.Clear();
        rows.Children.Add(Words("Looking at your brain", 14, "Soft", new Thickness(0, 10, 0, 10)));
    }

    void Fill()
    {
        var focus = Keyboard.FocusedElement as Button; string at = focus == null ? null : focus.Tag as string;
        rows.Children.Clear();
        open.IsEnabled = !opening && busy != "brain"; open.Content = opening ? "Opening second brain" : "Open second brain";
        object list; if (!Read(last).TryGetValue("rows", out list)) return;
        foreach (object o in (System.Collections.IEnumerable)list)
        {
            var d = (Dictionary<string, object>)o;
            rows.Children.Add(Row(d));
            if (Text(d, "id") == "brain" && choosing) rows.Children.Add(Choices());
        }
        if (at != null) foreach (var b in Buttons(rows)) if ((string)b.Tag == at) { b.Focus(); break; }
    }

    static IEnumerable<Button> Buttons(DependencyObject d)
    {
        foreach (object c in LogicalTreeHelper.GetChildren(d))
        {
            if (c is Button) yield return (Button)c;
            else if (c is DependencyObject) foreach (var b in Buttons((DependencyObject)c)) yield return b;
        }
    }

    UIElement Row(Dictionary<string, object> d)
    {
        string id = Text(d, "id"), look = Text(d, "tone"), label = Text(d, "label"), what = Text(d, "do");
        var g = new Grid { Margin = new Thickness(0, 10, 0, 10) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(32) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        string glyph; if (!Glyphs.TryGetValue(id, out glyph)) glyph = "";
        var sign = Words(look == "warn" ? "\uE7BA" : glyph, 19, look == "ok" ? "Ok" : look == "warn" ? "Warn" : "Soft", new Thickness(0, 1, 0, 0));
        sign.FontFamily = new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets"); sign.VerticalAlignment = VerticalAlignment.Center;
        AutomationProperties.SetName(sign, look == "ok" ? "In order" : look == "warn" ? "Needs a look" : "Off");
        g.Children.Add(sign);
        var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 10, 0) };
        words.Children.Add(Words(Text(d, "text"), 14, "Ink", new Thickness(0)));
        words.Children.Add(Words(Text(d, "sub"), 12, "Soft", new Thickness(0, 1, 0, 0)));
        Grid.SetColumn(words, 1); g.Children.Add(words);
        if (label != null)
        {
            var b = Small(busy == id ? Working(what) : label, id);
            AutomationProperties.SetName(b, label + ": " + Text(d, "text"));
            b.IsEnabled = busy == null;
            b.Click += async delegate { if (what == "pause") { choosing = !choosing; Fill(); } else await Do(what, id); };
            Grid.SetColumn(b, 2); g.Children.Add(b);
        }
        var line = new Border { BorderThickness = new Thickness(0, 1, 0, 0), Child = g };
        line.SetResourceReference(Border.BorderBrushProperty, "Line");
        return line;
    }

    static string Working(string what)
    {
        switch (what)
        {
            case "start": return "Starting";
            case "backup": return "Backing up";
            case "connect": return "Connecting";
            case "pause": return "Stopping";
            default: return "One moment";
        }
    }

    UIElement Choices()
    {
        var box = new StackPanel { Margin = new Thickness(32, 0, 0, 12) };
        var line = new WrapPanel();
        foreach (var c in new[] { new[] { "1 hour", "pause 60" }, new[] { "2 hours", "pause 120" }, new[] { "Until morning", "pause morning" }, new[] { "Switch off", "off" } })
        {
            string what = c[1]; var b = Small(c[0], what); b.Margin = new Thickness(0, 0, 8, 8); b.VerticalAlignment = VerticalAlignment.Top;
            b.Click += async delegate { await Do(what, "brain"); };
            line.Children.Add(b);
        }
        box.Children.Add(line);
        box.Children.Add(Words("After a pause it starts by itself. Switched off, it stays off until you start it: no upkeep and no backup.", 12, "Soft", new Thickness(0)));
        return box;
    }

    Button Small(string label, string tag)
    {
        return new Button { Content = label, Tag = tag, Style = (Style)window.FindResource("Base"), VerticalAlignment = VerticalAlignment.Center };
    }

    static TextBlock Words(string text, double size, string colour, Thickness margin)
    {
        var t = new TextBlock { Text = text, FontSize = size, TextWrapping = TextWrapping.Wrap, Margin = margin };
        t.SetResourceReference(TextBlock.ForegroundProperty, colour);
        return t;
    }

    static bool Dark()
    {
        using (var k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"))
            return k != null && Equals(k.GetValue("AppsUseLightTheme"), 0);
    }

    void Colours(bool dark)
    {
        // the brain page's own colours (page.css), so the two belong together
        string[] names = { "Bg", "Ink", "Soft", "Line", "Edge", "Over", "Accent", "OnAccent", "Ok", "Warn" };
        string[] light = { "#ffffff", "#16203c", "#46506c", "#1f16203c", "#4d16203c", "#1216203c", "#1f55b0", "#ffffff", "#14693f", "#9a5a00" };
        string[] night = { "#131b31", "#f0f4ff", "#bcc7e6", "#26f0f4ff", "#59f0f4ff", "#1af0f4ff", "#9cc0ff", "#0f1a33", "#7fe0ab", "#f0c25a" };
        for (int i = 0; i < names.Length; i++) window.Resources[names[i]] = new SolidColorBrush((Color)ColorConverter.ConvertFromString((dark ? night : light)[i]));
        if (!SystemParameters.HighContrast) return;
        foreach (string n in names) window.Resources[n] = n == "Bg" || n == "OnAccent" ? SystemColors.WindowBrush : n == "Accent" ? SystemColors.HighlightBrush : SystemColors.WindowTextBrush;
        window.Resources["OnAccent"] = SystemColors.HighlightTextBrush; window.Resources["Over"] = Brushes.Transparent;
    }

    void Mark(string look)
    {
        if (look == tone) return;
        tone = look;
        using (var small = Sign(look, Forms.SystemInformation.SmallIconSize.Width))
        {
            IntPtr old = drawn; drawn = small.GetHicon(); icon.Icon = Drawing.Icon.FromHandle(drawn);
            if (old != IntPtr.Zero) DestroyIcon(old);
        }
    }

    static Drawing.Bitmap Sign(string look, int n)
    {
        var small = new Drawing.Bitmap(n, n, Drawing.Imaging.PixelFormat.Format32bppArgb);
        using (var whole = new Drawing.Bitmap(Part("icon.png")))
        {
            using (var g = Drawing.Graphics.FromImage(small))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic; g.SmoothingMode = SmoothingMode.AntiAlias; g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                using (var how = new ImageAttributes())
                {
                    if (look == "off")                          // as it was left: grey
                        how.SetColorMatrix(new ColorMatrix(new[] { new[] { .3f, .3f, .3f, 0, 0 }, new[] { .59f, .59f, .59f, 0, 0 }, new[] { .11f, .11f, .11f, 0, 0 }, new[] { 0, 0, 0, .7f, 0 }, new[] { 0, 0, 0, 0, 1f } }));
                    how.SetWrapMode(WrapMode.TileFlipXY);
                    g.DrawImage(whole, new Drawing.Rectangle(0, 0, n, n), 0, 0, whole.Width, whole.Height, Drawing.GraphicsUnit.Pixel, how);
                }
                if (look == "warn")                             // needs a look: a yellow dot
                {
                    float d = n * .5f;
                    using (var rim = new Drawing.SolidBrush(Drawing.Color.FromArgb(0x13, 0x1b, 0x31))) g.FillEllipse(rim, n - d, n - d, d, d);
                    using (var dot = new Drawing.SolidBrush(Drawing.Color.FromArgb(0xff, 0xc8, 0x3d))) g.FillEllipse(dot, n - d + 1, n - d + 1, d - 2, d - 2);
                }
            }
        }
        return small;
    }

    // ------------------------------------------------------------ starting with Windows: only when you tick it
    static bool IsAlways() { using (var k = Registry.CurrentUser.OpenSubKey(RunKey)) return k != null && k.GetValue(RunName) != null; }

    static void Always(bool yes)
    {
        using (var k = Registry.CurrentUser.CreateSubKey(RunKey))
            if (yes) k.SetValue(RunName, "\"" + Assembly.GetExecutingAssembly().Location + "\" --quiet"); else k.DeleteValue(RunName, false);
    }

    // ------------------------------------------------------------ to a file, to check its look without showing the screen
    public void Draw(string json, string png, bool dark)
    {
        var d = Read(json); last = json; choosing = True(d, "choosing"); busy = Text(d, "busy");
        Colours(dark); Fill(); Say(Text(d, "said"));
        var root = (FrameworkElement)window.FindName("root"); window.Content = null;
        foreach (object key in window.Resources.Keys) root.Resources[key] = window.Resources[key];
        TextElement(root);
        root.Width = window.Width; root.Measure(new Size(window.Width, double.PositiveInfinity)); root.Arrange(new Rect(root.DesiredSize)); root.UpdateLayout();
        var to = new RenderTargetBitmap((int)Math.Ceiling(root.ActualWidth * 2), (int)Math.Ceiling(root.ActualHeight * 2), 192, 192, PixelFormats.Pbgra32);
        to.Render(root);
        var e = new PngBitmapEncoder(); e.Frames.Add(BitmapFrame.Create(to));
        using (var f = File.Create(png)) e.Save(f);
    }

    void TextElement(DependencyObject root)
    {
        System.Windows.Documents.TextElement.SetFontFamily(root, window.FontFamily); System.Windows.Documents.TextElement.SetFontSize(root, window.FontSize);
    }

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int what, ref int value, int size);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
}
