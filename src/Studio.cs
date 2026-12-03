using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.ComponentModel;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Interop;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Markup;
using System.Windows.Threading;
using Microsoft.Win32;

[assembly: AssemblyTitle("G27 Studio")]
[assembly: AssemblyDescription("Control visual del Logitech G27 para Chiaki-ng")]
[assembly: AssemblyVersion("1.1.1.0")]
[assembly: AssemblyFileVersion("1.1.1.0")]

namespace G27Studio {
class Studio : Window {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd,int attribute,ref int value,int size);
    static readonly Brush Mint = Brush("#68DFB5"), Muted = Brush("#8D9BB2"), Panel = Brush("#171E2B"), Ink = Brush("#EDF1F7");
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    Process worker;
    StreamWriter input;
    bool closing, syncing, running, connected;
    Dictionary<string,object> settings, mapping;
    readonly Dictionary<string,Slider> sliders = new Dictionary<string,Slider>();
    readonly Dictionary<string,ComboBox> combos = new Dictionary<string,ComboBox>();
    readonly Dictionary<string,Button> padButtons = new Dictionary<string,Button>();
    readonly Dictionary<int,Button> physical = new Dictionary<int,Button>();
    readonly Dictionary<string,FrameworkElement> pages = new Dictionary<string,FrameworkElement>();
    readonly Dictionary<string,Button> navigation = new Dictionary<string,Button>();
    CheckBox invert;
    TextBlock title, subtitle, deviceText, bridgeText, forceText, wheelValue, gasValue, brakeValue, rumbleValue, eventsText, selectionText, notice;
    TextBox logBox, profileName;
    ComboBox targetBox, physicalBox, profiles, deviceBox;
    Button startButton;
    ProgressBar gasBar, brakeBar, largeBar, smallBar;
    ContentControl content;
    RotateTransform rotation = new RotateTransform(0,150,150);
    TranslateTransform stick = new TranslateTransform();
    TranslateTransform rightStick = new TranslateTransform();
    DispatcherTimer applyTimer;
    string selectedTarget = "XUSB_GAMEPAD_A";
    int selectedButton = 1;
    string deviceSignature = "";
    readonly List<string> log = new List<string>();
    static readonly string[] Targets = {"XUSB_GAMEPAD_A","XUSB_GAMEPAD_B","XUSB_GAMEPAD_X","XUSB_GAMEPAD_Y","XUSB_GAMEPAD_LEFT_SHOULDER","XUSB_GAMEPAD_RIGHT_SHOULDER","XUSB_GAMEPAD_BACK","XUSB_GAMEPAD_START","XUSB_GAMEPAD_LEFT_THUMB","XUSB_GAMEPAD_RIGHT_THUMB","LS_UP","LS_DOWN","XUSB_GAMEPAD_GUIDE","TRIGGER_R2","TRIGGER_L2","XUSB_GAMEPAD_DPAD_UP","XUSB_GAMEPAD_DPAD_DOWN","XUSB_GAMEPAD_DPAD_LEFT","XUSB_GAMEPAD_DPAD_RIGHT","RS_UP","RS_DOWN","RS_LEFT","RS_RIGHT","TOUCHPAD"};
    static readonly string[] Labels = {"A / Cruz","B / Círculo","X / Cuadrado","Y / Triángulo","LB / L1","RB / R1","Back / Share","Start / Options","L3","R3","Stick izquierdo ↑","Stick izquierdo ↓","PS / Guide","R2 / Acelerador","L2 / Freno","Cruceta ↑","Cruceta ↓","Cruceta ←","Cruceta →","Joystick derecho · Arriba ↑","Joystick derecho · Abajo ↓","Joystick derecho · Izquierda ←","Joystick derecho · Derecha →","Panel táctil · Clic (T en Chiaki)"};

    static Brush Brush(string hex) { return (Brush)new BrushConverter().ConvertFromString(hex); }
    static Dictionary<string,object> Dict(object v) { return (Dictionary<string,object>)v; }
    static object[] Arr(object v) { return ((IEnumerable)v).Cast<object>().ToArray(); }
    static int Num(object v) { return Convert.ToInt32(v); }
    static string Str(object v) { return v == null ? "" : Convert.ToString(v); }
    static TextBlock Text(string value, double size, Brush color) { return new TextBlock {Text=value, FontSize=size, Foreground=color, TextWrapping=TextWrapping.Wrap}; }
    static StackPanel Stack() { return new StackPanel(); }
    static StackPanel Row() { return new StackPanel {Orientation=Orientation.Horizontal}; }
    static Border Card(UIElement child) { return new Border {Background=Panel, CornerRadius=new CornerRadius(14), Padding=new Thickness(22), Margin=new Thickness(0,0,16,16), Child=child}; }
    Button Btn(string label, Action action, bool primary=false) {
        var b=new Button {Content=label};
        if(primary) {b.Background=Mint; b.Foreground=Brush("#0D2420"); b.BorderBrush=Mint; b.FontWeight=FontWeights.SemiBold;}
        b.Click+=(s,e)=>action(); return b;
    }
    void Send(object data) {
        if(worker==null || worker.HasExited) { if(!closing) Alert("El motor no está disponible. Cierra y vuelve a abrir G27 Studio."); return; }
        try {input.WriteLine(json.Serialize(data));input.Flush();}
        catch(Exception e) {if(!closing) Alert(e.Message);}
    }
    void Cmd(string cmd) {Send(new {cmd=cmd});}
    void Alert(string message) {notice.Text=message; notice.Foreground=Brush("#FFBB86"); AddLog(message);}
    void AddLog(string message) {
        var line=DateTime.Now.ToString("HH:mm:ss")+"  "+message;
        log.Add(line); if(log.Count>600) log.RemoveAt(0);
        logBox.Text=String.Join(Environment.NewLine,log); logBox.ScrollToEnd();
    }
    bool Confirm(string text) {return MessageBox.Show(this,text,"G27 Studio",MessageBoxButton.YesNo,MessageBoxImage.Question)==MessageBoxResult.Yes;}

    public Studio() {
        Title="G27 Studio"; Width=1240; Height=860; MinWidth=1040; MinHeight=700;
        WindowStartupLocation=WindowStartupLocation.CenterScreen; Background=Brush("#101520"); Foreground=Ink; FontFamily=new FontFamily("Segoe UI");
        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Theme.xaml")) Resources.MergedDictionaries.Add((ResourceDictionary)XamlReader.Load(stream));
        var shell=new Grid(); shell.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(204)}); shell.ColumnDefinitions.Add(new ColumnDefinition()); Content=shell;
        var side=new DockPanel {Background=Brush("#0B1019"),LastChildFill=true}; shell.Children.Add(side);
        var brand=Stack(); brand.Margin=new Thickness(24,30,16,30); brand.Children.Add(Text("G27",34,Mint)); brand.Children.Add(Text("S T U D I O",12,Muted)); DockPanel.SetDock(brand,Dock.Top); side.Children.Add(brand);
        var foot=Stack(); foot.Margin=new Thickness(24); foot.Children.Add(Text("LOCAL · WINDOWS",10,Muted)); foot.Children.Add(Text("v1.1.0 · Preview",12,Muted)); DockPanel.SetDock(foot,Dock.Bottom); side.Children.Add(foot);
        var nav=Stack();nav.Margin=new Thickness(14,12,6,0);side.Children.Add(nav);
        var main=new Grid {Margin=new Thickness(30,26,14,16)}; Grid.SetColumn(main,1);shell.Children.Add(main);
        main.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});main.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});main.RowDefinitions.Add(new RowDefinition());main.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});
        var header=new DockPanel {Margin=new Thickness(0,0,16,24)};
        startButton=Btn("▶  Iniciar puente",()=>{FlushSettings();Cmd(running?"stop":"start");},true);startButton.MinWidth=165;
        DockPanel.SetDock(startButton,Dock.Right);header.Children.Add(startButton);
        var heading=Stack();title=Text("Tu volante, conectado.",28,Ink);title.FontWeight=FontWeights.SemiBold;subtitle=Text("Control, respuesta y precisión en un solo lugar.",13,Muted);subtitle.Margin=new Thickness(0,5,0,0);heading.Children.Add(title);heading.Children.Add(subtitle);header.Children.Add(heading);main.Children.Add(header);
        var statuses=new UniformGrid {Columns=3,Margin=new Thickness(0,0,0,4)};Grid.SetRow(statuses,1);main.Children.Add(statuses);
        statuses.Children.Add(StatusCard("01  DISPOSITIVO",out deviceText));statuses.Children.Add(StatusCard("02  PUENTE",out bridgeText));statuses.Children.Add(StatusCard("03  FUERZA",out forceText));
        content=new ContentControl {HorizontalContentAlignment=HorizontalAlignment.Stretch,VerticalContentAlignment=VerticalAlignment.Stretch};Grid.SetRow(content,2);main.Children.Add(content);
        notice=Text("Listo para conectar tu G27. El puente no se inicia automáticamente.",12,Muted);notice.Margin=new Thickness(0,8,16,0);Grid.SetRow(notice,3);main.Children.Add(notice);
        pages["Panel"]=Dashboard();pages["Respuesta"]=Response();pages["Asignaciones"]=Mapping();pages["Perfiles"]=Profiles();pages["Diagnóstico"]=Diagnostics();pages["Guía"]=Guide();
        foreach(var pair in new[]{new[]{"Panel","◉  Panel en vivo"},new[]{"Respuesta","≋  Fuerza y respuesta"},new[]{"Asignaciones","⊞  Asignaciones"},new[]{"Perfiles","▣  Perfiles"},new[]{"Diagnóstico","⌁  Diagnóstico"},new[]{"Guía","?  Guía rápida"}}) {
            string key=pair[0]; var b=Btn(pair[1],()=>Navigate(key));b.HorizontalContentAlignment=HorizontalAlignment.Left;b.Padding=new Thickness(12,13,8,13);navigation[key]=b;nav.Children.Add(b);
        }
        applyTimer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(300)};applyTimer.Tick+=(s,e)=>FlushSettings();
        SourceInitialized+=(s,e)=>{try {int dark=1;DwmSetWindowAttribute(new WindowInteropHelper(this).Handle,20,ref dark,4);}catch{}};
        Loaded+=(s,e)=>StartWorker(); Closing+=OnClosing;Navigate("Panel");
    }
    Border StatusCard(string label,out TextBlock value) {var s=Stack();s.Children.Add(Text(label,10,Muted));value=Text("Esperando…",15,Ink);value.Margin=new Thickness(0,8,0,0);s.Children.Add(value);return Card(s);}
    void Navigate(string key) {
        content.Content=pages[key];title.Text=key=="Panel"?"Tu volante, conectado.":key;
        var desc=new Dictionary<string,string>{{"Panel","Tu G27 y el mando virtual, en tiempo real."},{"Respuesta","Ajusta el tacto. Los cambios se guardan y aplican automáticamente."},{"Asignaciones","Elige un control del mando y pulsa el botón físico que lo activará."},{"Perfiles","Una configuración para cada forma de conducir."},{"Diagnóstico","Comprueba la señal y encuentra lo que está pasando."},{"Guía","De la conexión a la primera vuelta."}};
        subtitle.Text=desc[key];foreach(var kv in navigation) {kv.Value.Background=kv.Key==key?Brush("#24382F"):Brush("#0B1019");kv.Value.BorderBrush=kv.Key==key?Mint:Brush("#0B1019");}
    }
    FrameworkElement Dashboard() {
        var body=Stack();var grid=new Grid();grid.ColumnDefinitions.Add(new ColumnDefinition());grid.ColumnDefinitions.Add(new ColumnDefinition());
        var left=Stack();left.Children.Add(Text("LOGITECH G27",11,Muted));
        var wheel=new Canvas {Width=300,Height=300,RenderTransform=rotation};
        wheel.Children.Add(new Ellipse {Width=256,Height=256,Stroke=Brush("#303B50"),StrokeThickness=26,Margin=new Thickness(22)});
        wheel.Children.Add(new Ellipse {Width=256,Height=256,Stroke=Brush("#64738D"),StrokeThickness=2,Margin=new Thickness(22)});
        var mark=new Rectangle {Width=8,Height=24,Fill=Mint,RadiusX=3,RadiusY=3};Canvas.SetLeft(mark,146);Canvas.SetTop(mark,12);wheel.Children.Add(mark);
        foreach(var p in new[]{"M 40,130 L 138,133 138,166 48,158 Z","M 260,130 L 162,133 162,166 252,158 Z","M 132,164 L 168,164 164,265 136,265 Z"}) wheel.Children.Add(new System.Windows.Shapes.Path {Data=Geometry.Parse(p),Fill=Brush("#526078")});
        var hub=new Ellipse {Width=86,Height=86,Fill=Brush("#101520"),Stroke=Brush("#7687A2"),StrokeThickness=2};Canvas.SetLeft(hub,107);Canvas.SetTop(hub,107);wheel.Children.Add(hub);
        var badge=Text("G27",20,Ink);badge.FontWeight=FontWeights.Bold;Canvas.SetLeft(badge,129);Canvas.SetTop(badge,136);wheel.Children.Add(badge);
        var wheelView=new Viewbox {Height=230,Stretch=Stretch.Uniform,Child=wheel,Margin=new Thickness(0,10,0,8)};left.Children.Add(wheelView);
        wheelValue=Text("0 % · dirección",14,Mint);wheelValue.HorizontalAlignment=HorizontalAlignment.Center;left.Children.Add(wheelValue);
        var pedals=new UniformGrid {Columns=2,Margin=new Thickness(0,18,0,0)};pedals.Children.Add(Meter("ACELERADOR / R2",out gasValue,out gasBar));pedals.Children.Add(Meter("FRENO / L2",out brakeValue,out brakeBar));left.Children.Add(pedals);
        var lc=Card(left);grid.Children.Add(lc);
        var right=Stack();right.Children.Add(Text("MANDO VIRTUAL · XBOX → PLAYSTATION",11,Muted));right.Children.Add(Gamepad());right.Children.Add(Text("Pulsa un botón del dibujo para asignarlo.",12,Muted));
        var meters=Stack();meters.Margin=new Thickness(0,18,0,0);rumbleValue=Text("VIBRACIÓN RECIBIDA   0 / 0",11,Muted);meters.Children.Add(rumbleValue);largeBar=new ProgressBar {Maximum=255,Margin=new Thickness(0,10,0,7)};smallBar=new ProgressBar {Maximum=255};meters.Children.Add(largeBar);meters.Children.Add(smallBar);right.Children.Add(meters);
        var rc=Card(right);Grid.SetColumn(rc,1);grid.Children.Add(rc);body.Children.Add(grid);
        var quick=Stack();quick.Children.Add(Text("A tu medida",18,Ink));quick.Children.Add(Text("La dureza y la vibración tienen controles independientes. Empieza con los valores de referencia y afina desde ahí.",13,Muted));
        var row=Row();row.Margin=new Thickness(0,16,0,0);row.Children.Add(Btn("Ajustar respuesta →",()=>Navigate("Respuesta"),true));row.Children.Add(Btn("Configurar botones",()=>Navigate("Asignaciones")));row.Children.Add(Btn("Recalibrar pedales",()=>Cmd("calibrate")));quick.Children.Add(row);body.Children.Add(Card(quick));return new ScrollViewer {Content=body};
    }
    StackPanel Meter(string label,out TextBlock value,out ProgressBar bar) {var s=Stack();s.Margin=new Thickness(0,0,14,0);s.Children.Add(Text(label,10,Muted));value=Text("0 %",20,Ink);value.Margin=new Thickness(0,5,0,8);s.Children.Add(value);bar=new ProgressBar {Maximum=255};s.Children.Add(bar);return s;}
    FrameworkElement Gamepad() {
        var c=new Canvas {Width=390,Height=240};
        c.Children.Add(new System.Windows.Shapes.Path {Data=Geometry.Parse("M 80,47 C 48,48 31,85 23,131 L 9,191 C 4,223 35,232 55,211 L 97,168 L 293,168 L 335,211 C 355,232 386,223 381,191 L 367,131 C 359,85 342,48 310,47 Z"),Fill=Brush("#252F42"),Stroke=Brush("#53637D"),StrokeThickness=2});
        PadButton(c,"LB",4,45,18,85,25);PadButton(c,"RB",5,260,18,85,25);
        PadButton(c,"LT",14,48,0,60,22);PadButton(c,"RT",13,282,0,60,22);
        PadButton(c,"A",0,305,110,32,32);PadButton(c,"B",1,338,78,32,32);PadButton(c,"X",2,272,78,32,32);PadButton(c,"Y",3,305,46,32,32);
        PadButton(c,"↑",15,170,120,28,28);PadButton(c,"↓",16,170,174,28,28);PadButton(c,"←",17,143,147,28,28);PadButton(c,"→",18,197,147,28,28);
        PadButton(c,"L3",8,63,75,46,46);padButtons[Targets[8]].RenderTransform=stick;
        PadButton(c,"R3",9,255,151,34,34);padButtons[Targets[9]].RenderTransform=rightStick;
        PadButton(c,"↑",19,260,124,24,24);PadButton(c,"↓",20,260,188,24,24);
        PadButton(c,"←",21,227,156,24,24);PadButton(c,"→",22,293,156,24,24);
        PadButton(c,"PANEL",23,140,39,108,28);
        PadButton(c,"‹",6,142,76,26,26);PadButton(c,"PS",12,177,74,36,36);PadButton(c,"≡",7,222,76,26,26);
        return new Viewbox {Child=c,Height=240,Margin=new Thickness(0,8,0,8),Stretch=Stretch.Uniform};
    }
    void PadButton(Canvas c,string label,int target,double x,double y,double width,double height) {
        var b=Btn(label,()=>{selectedTarget=Targets[target];targetBox.SelectedIndex=target;Navigate("Asignaciones");UpdateSelection();});
        b.Width=width;b.Height=height;b.Padding=new Thickness(0);b.Margin=new Thickness(0);b.ToolTip=Labels[target];b.FontSize=12;
        Canvas.SetLeft(b,x);Canvas.SetTop(b,y);c.Children.Add(b);padButtons[Targets[target]]=b;
    }
    void AddSlider(StackPanel parent,string key,string label,int min,int max,string help) {
        var heading=new DockPanel();var number=Text(min.ToString()+(key=="force"?" / 20":" %"),17,Mint);DockPanel.SetDock(number,Dock.Right);heading.Children.Add(number);heading.Children.Add(Text(label,15,Ink));parent.Children.Add(heading);
        var slider=new Slider {Minimum=min,Maximum=max,SmallChange=1,LargeChange=5};sliders[key]=slider;
        slider.ValueChanged+=(s,e)=>{number.Text=((int)slider.Value).ToString()+(key=="force"?" / 20":" %");QueueSettings();};parent.Children.Add(slider);var h=Text(help,12,Muted);h.Margin=new Thickness(0,0,0,22);parent.Children.Add(h);
    }
    ComboBox AddCombo(StackPanel parent,string key,string label,string[] values,string[] labels) {
        parent.Children.Add(Text(label,13,Muted));var cb=new ComboBox();for(int i=0;i<values.Length;i++) cb.Items.Add(new ComboBoxItem {Content=labels[i],Tag=values[i]});cb.SelectedIndex=0;
        cb.SelectionChanged+=(s,e)=>QueueSettings();combos[key]=cb;parent.Children.Add(cb);return cb;
    }
    FrameworkElement Response() {
        var body=Stack();var columns=new Grid();columns.ColumnDefinitions.Add(new ColumnDefinition());columns.ColumnDefinitions.Add(new ColumnDefinition());
        var a=Stack();a.Children.Add(Text("Fuerza y vibración",20,Ink));a.Children.Add(new Border {Height=22});
        AddSlider(a,"force","Dureza del centrado",0,20,"Resorte independiente; permanece activo sin vibración.");
        AddSlider(a,"vibration","Intensidad de vibración",0,100,"Límite máximo de la fuerza que producen las señales del juego.");
        AddSlider(a,"vibration_min","Umbral de señal",0,100,"0 conserva las vibraciones suaves. Subirlo elimina señales débiles.");
        AddCombo(a,"centering","Centrado",new[]{"spring","native","off"},new[]{"Resorte permanente · recomendado","Autocentrado del controlador","Sin centrado"});
        AddCombo(a,"vibration_mode","Carácter de la vibración",new[]{"scaled","max","buzz","square","dirt","bumpy","shake"},new[]{"Proporcional · recomendado","Máximo","Zumbido","Cuadrada (SDK)","Tierra (SDK)","Baches (SDK)","Sacudidas"});
        columns.Children.Add(Card(a));var b=Stack();b.Children.Add(Text("Dirección y dispositivo",20,Ink));b.Children.Add(new Border {Height=22});
        AddSlider(b,"sensitivity","Sensibilidad de dirección",25,200,"100 % conserva el recorrido original del puente.");AddSlider(b,"deadzone","Zona muerta central",0,25,"Ignora pequeños movimientos cerca del centro.");
        invert=new CheckBox {Content="Invertir dirección"};invert.Checked+=(s,e)=>QueueSettings();invert.Unchecked+=(s,e)=>QueueSettings();b.Children.Add(invert);
        AddCombo(b,"engine","Motor de fuerza",new[]{"auto","sdl","logitech"},new[]{"Automático · SDL / Logitech","SDL · DirectInput","Logitech SDK"});
        b.Children.Add(Text("Dispositivo de entrada",13,Muted));deviceBox=new ComboBox();deviceBox.Items.Add(new ComboBoxItem {Content="Automático · Logitech G27",Tag=""});deviceBox.SelectedIndex=0;deviceBox.SelectionChanged+=(s,e)=>QueueSettings();b.Children.Add(deviceBox);
        b.Children.Add(Text("Cambiar el dispositivo detiene el puente. El modo nativo no garantiza la dureza original. En SDL, los modos Tierra, Baches y Cuadrada usan una onda senoidal.",12,Muted));
        var reset=Btn("↺  Restaurar valores por defecto",()=>{applyTimer.Stop();Cmd("defaults");});reset.Margin=new Thickness(0,24,0,8);b.Children.Add(reset);b.Children.Add(Text("Dureza 16 · Vibración 80 · Umbral 0\nEl mapeo de botones se conserva.",12,Muted));var bc=Card(b);Grid.SetColumn(bc,1);columns.Children.Add(bc);body.Children.Add(columns);return new ScrollViewer {Content=body};
    }
    FrameworkElement Mapping() {
        var body=Stack();var top=Stack();top.Children.Add(Text("1. Elige el control de destino",18,Ink));
        targetBox=new ComboBox {Width=330,HorizontalAlignment=HorizontalAlignment.Left};for(int i=0;i<Targets.Length;i++) targetBox.Items.Add(new ComboBoxItem {Content=Labels[i],Tag=Targets[i]});targetBox.SelectedIndex=0;targetBox.SelectionChanged+=(s,e)=>{selectedTarget=ComboValue(targetBox);UpdateSelection();};top.Children.Add(targetBox);
        var r=Row();r.Children.Add(Btn("◎  Detectar pulsación física",()=>Send(new{cmd="capture",target=selectedTarget}),true));r.Children.Add(Btn("Cancelar detección",()=>Cmd("cancel_capture")));top.Children.Add(r);
        top.Children.Add(Text("Joystick derecho: mantiene la dirección mientras pulses el botón y vuelve al centro al soltarlo. Panel táctil: envía T solo con Chiaki al frente; T debe estar asignada a Touchpad en Chiaki.",12,Muted));
        selectionText=Text("O selecciona un botón físico abajo y asígnalo manualmente.",13,Muted);selectionText.Margin=new Thickness(0,8,0,10);top.Children.Add(selectionText);
        var buttons=new UniformGrid {Columns=8};for(int i=1;i<=32;i++) {int n=i;var button=Btn(i.ToString("00"),()=>{selectedButton=n;physicalBox.SelectedIndex=n-1;UpdateSelection();});button.Padding=new Thickness(8);physical[n]=button;buttons.Children.Add(button);}top.Children.Add(buttons);
        var assign=Row();physicalBox=new ComboBox {Width=135};for(int i=1;i<=32;i++) physicalBox.Items.Add("Botón "+i);physicalBox.SelectedIndex=0;physicalBox.SelectionChanged+=(s,e)=>{selectedButton=physicalBox.SelectedIndex+1;UpdateSelection();};assign.Children.Add(physicalBox);assign.Children.Add(Btn("Asignar",()=>Send(new{cmd="map",button=selectedButton,target=selectedTarget}),true));assign.Children.Add(Btn("Quitar asignación",()=>Send(new{cmd="map",button=selectedButton,target=""})));top.Children.Add(assign);body.Children.Add(Card(top));
        var axes=Stack();axes.Children.Add(Text("2. Ejes y pedales",18,Ink));axes.Children.Add(Text("Mueve un solo eje durante la detección. Recalibra el reposo con los pedales sueltos.",12,Muted));
        var axisGrid=new UniformGrid {Columns=3,Margin=new Thickness(0,15,0,0)};
        foreach(var pair in new[]{new[]{"wheel","Dirección"},new[]{"gas","Acelerador"},new[]{"brake","Freno"}}) {var col=Stack();string key=pair[0];col.Children.Add(Text(pair[1],14,Ink));var cb=new ComboBox();foreach(var axis in new[]{"X","Y","Z","R","U","V"}) cb.Items.Add(new ComboBoxItem {Content=axis,Tag=axis});cb.SelectedIndex=0;combos["axis_"+key]=cb;cb.SelectionChanged+=(s,e)=>{if(!syncing && mapping!=null) Send(new{cmd="axes",axes=new{wheel=ComboValue(combos["axis_wheel"]),gas=ComboValue(combos["axis_gas"]),brake=ComboValue(combos["axis_brake"])}});};col.Children.Add(cb);col.Children.Add(Btn("Detectar eje",()=>Send(new{cmd="learn_axis",role=key})));axisGrid.Children.Add(col);}axes.Children.Add(axisGrid);
        var actions=Row();actions.Children.Add(Btn("Recalibrar reposo",()=>Cmd("calibrate")));actions.Children.Add(Btn("Importar g27_map.json",ImportMap));actions.Children.Add(Btn("Restaurar mapeo",()=>{if(Confirm("¿Restaurar ejes y botones originales? Los ajustes de fuerza se conservan."))Cmd("reset_mapping");}));axes.Children.Add(actions);body.Children.Add(Card(axes));return new ScrollViewer {Content=body};
    }
    FrameworkElement Profiles() {
        var p=Stack();p.Children.Add(Text("Guarda tu configuración",22,Ink));p.Children.Add(Text("Cada perfil incluye fuerza, vibración, dirección y asignaciones. Guardar con el mismo nombre reemplaza ese perfil.",13,Muted));profileName=new TextBox {MaxLength=50,Text="Mi configuración",Margin=new Thickness(0,20,8,10)};p.Children.Add(profileName);p.Children.Add(Btn("Guardar perfil actual",()=>{FlushSettings();Send(new{cmd="save_profile",name=profileName.Text});},true));
        p.Children.Add(new Border {Height=25});p.Children.Add(Text("Perfiles guardados",18,Ink));profiles=new ComboBox();p.Children.Add(profiles);var row=Row();row.Children.Add(Btn("Cargar perfil",()=>{if(profiles.SelectedItem!=null) {applyTimer.Stop();Send(new{cmd="load_profile",name=Str(profiles.SelectedItem)});}}));row.Children.Add(Btn("Eliminar",()=>{if(profiles.SelectedItem!=null && Confirm("¿Eliminar el perfil seleccionado?"))Send(new{cmd="delete_profile",name=Str(profiles.SelectedItem)});}));p.Children.Add(row);
        p.Children.Add(new Border {Height=20});p.Children.Add(Text("Los ajustes se guardan en tu cuenta de Windows. No necesitas iniciar sesión ni conexión a Internet.",13,Muted));return new ScrollViewer {Content=Card(p)};
    }
    FrameworkElement Diagnostics() {
        var body=Stack();var p=Stack();p.Children.Add(Text("Prueba de vibración",20,Ink));p.Children.Add(Text("Cada prueba dura 1,5 segundos y puede mover el volante. Conserva tu ajuste de centrado e intensidad. También funciona con el puente detenido.",13,Muted));
        var row=Row();row.Margin=new Thickness(0,16,0,4);foreach(var pair in new[]{new[]{5,0},new[]{15,1},new[]{60,2},new[]{130,3},new[]{255,4}}) {int level=pair[0];string[] labels={"Muy suave","Suave","Media","Alta","Máxima"};row.Children.Add(Btn(labels[pair[1]],()=>{FlushSettings();Send(new{cmd="test",level=level});}));}p.Children.Add(row);p.Children.Add(Btn("■  Detener todos los efectos",()=>Cmd("stop")));eventsText=Text("0 eventos recibidos de Chiaki",13,Mint);p.Children.Add(eventsText);body.Children.Add(Card(p));
        var logs=Stack();var actions=Row();actions.Children.Add(Btn("Exportar diagnóstico",ExportLog));actions.Children.Add(Btn("Limpiar registro",()=>{log.Clear();logBox.Clear();}));logs.Children.Add(actions);logBox=new TextBox {IsReadOnly=true,AcceptsReturn=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Height=245,FontFamily=new FontFamily("Consolas"),FontSize=12};logs.Children.Add(logBox);body.Children.Add(Card(logs));return new ScrollViewer {Content=body};
    }
    FrameworkElement Guide() {
        var p=Stack();foreach(var block in new[]{
            new[]{"01  Conecta y comprueba","Conecta el G27. El panel muestra sus movimientos sin activar fuerzas. Suelta los pedales para calibrar su reposo y comprueba las asignaciones."},
            new[]{"02  Inicia el puente","Pulsa Iniciar puente y abre Chiaki-ng. Selecciona el mando Xbox 360 virtual y activa la vibración. ViGEmBus debe estar instalado; si ya funcionaba con tus .bat, no lo reinstales."},
            new[]{"03  Ajusta el tacto","La dureza por defecto es 16/20. La vibración es 80/100 y el umbral 0. Usa Resorte permanente para mantener centrado y vibración simultáneamente. Los cambios se aplican automáticamente."},
            new[]{"04  Botones y perfiles","Pulsa un botón en el dibujo del mando, abre la detección y pulsa el botón físico. También puedes elegir uno de los 32 botones manualmente. Guarda un perfil para conservar la configuración completa."},
            new[]{"Si no vibra al pisar tierra","Mira la señal recibida en el panel. Con umbral 0 se procesan también las señales débiles. El puente recibe vibración del mando, no la superficie ni la fuerza real del vehículo. Prueba una vibración suave en Diagnóstico."},
            new[]{"Si falta fuerza o se desconecta","Revisa el estado Fuerza y el registro. SDL intenta recuperar el dispositivo al reconectarlo. Mantén los pedales sueltos al conectar. Cierra otros programas que controlen los efectos del volante."},
            new[]{"Acerca de esta versión","G27 Studio 1.0 Preview. Aplicación local independiente, sin afiliación con Logitech, Sony ni Chiaki-ng. Cerrar la ventana detiene el puente. La validación física del tacto requiere tu volante y una sesión de juego."}}) {var t=Text(block[0],18,Ink);t.Margin=new Thickness(0,0,0,8);p.Children.Add(t);var d=Text(block[1],14,Muted);d.Margin=new Thickness(0,0,0,25);p.Children.Add(d);}return new ScrollViewer {Content=Card(p)};
    }
    static string ComboValue(ComboBox cb) {return cb.SelectedItem is ComboBoxItem?Str(((ComboBoxItem)cb.SelectedItem).Tag):"";}
    void SetCombo(string key,string value) {var cb=combos[key];foreach(ComboBoxItem item in cb.Items) if(Str(item.Tag)==value) {cb.SelectedItem=item;break;}}
    void QueueSettings() {if(syncing || settings==null || applyTimer==null)return;applyTimer.Stop();applyTimer.Start();}
    void FlushSettings() {
        if(applyTimer==null || !applyTimer.IsEnabled || settings==null)return;applyTimer.Stop();
        var s=new Dictionary<string,object>(settings);foreach(var kv in sliders)s[kv.Key]=(int)kv.Value.Value;
        foreach(var key in new[]{"centering","engine","vibration_mode"})s[key]=ComboValue(combos[key]);s["invert"]=invert.IsChecked==true;
        string dev=ComboValue(deviceBox);s["device"]=dev==""?null:(object)Int32.Parse(dev);
        Send(new{cmd="settings",settings=s});
    }
    void UpdateSelection() {
        if(selectionText==null)return;string current="Sin asignación";
        if(mapping!=null) {var b=Dict(mapping["buttons"]);object v;if(b.TryGetValue(selectedButton.ToString(),out v)) {int i=Array.IndexOf(Targets,Str(v));current=i>=0?Labels[i]:Str(v);}else current="Sin asignación";}
        selectionText.Text="Botón físico "+selectedButton+"  ·  Actual: "+current+"  →  Destino: "+Labels[Math.Max(0,Array.IndexOf(Targets,selectedTarget))];
        foreach(var kv in physical)kv.Value.BorderBrush=kv.Key==selectedButton?Mint:Brush("#364055");
    }
    void ImportMap() {var d=new OpenFileDialog {Filter="Mapeo G27 (*.json)|*.json"};if(d.ShowDialog(this)==true)Send(new{cmd="import_map",path=d.FileName});}
    void ExportLog() {var d=new SaveFileDialog {Filter="Diagnóstico (*.txt)|*.txt",FileName="G27Studio-diagnostico.txt"};if(d.ShowDialog(this)==true) {try {File.WriteAllText(d.FileName,"G27 Studio 1.0 Preview\r\n"+DateTime.Now+"\r\nAjustes: "+json.Serialize(settings)+"\r\n"+String.Join("\r\n",log),Encoding.UTF8);notice.Text="Diagnóstico exportado.";}catch(Exception ex){Alert(ex.Message);}}}
    void StartWorker() {
        try {
            var psi=new ProcessStartInfo(System.IO.Path.Combine(root,"runtime","python.exe"),"-u \""+System.IO.Path.Combine(root,"backend","studio.py")+"\"") {UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8,WorkingDirectory=root};
            worker=new Process {StartInfo=psi,EnableRaisingEvents=true};
            worker.OutputDataReceived+=(s,e)=>{if(e.Data!=null && !closing)Dispatcher.BeginInvoke(new Action(()=>Receive(e.Data)));};
            worker.ErrorDataReceived+=(s,e)=>{if(e.Data!=null && !closing)Dispatcher.BeginInvoke(new Action(()=>Alert(e.Data)));};
            worker.Exited+=(s,e)=>{if(!closing)Dispatcher.BeginInvoke(new Action(()=>{running=false;startButton.Content="Motor desconectado";startButton.IsEnabled=false;Alert("El motor se cerró. Revisa el diagnóstico y vuelve a abrir la aplicación.");}));};
            worker.Start();input=new StreamWriter(worker.StandardInput.BaseStream,new UTF8Encoding(false));input.AutoFlush=true;worker.BeginOutputReadLine();worker.BeginErrorReadLine();
        }catch(Exception e) {Alert("No se pudo iniciar el motor: "+e.Message);}
    }
    void Receive(string line) {
        try {
            var d=json.Deserialize<Dictionary<string,object>>(line);string type=Str(d["type"]);
            if(type=="error") {Alert(Str(d["message"]));return;}
            if(type=="log") {AddLog(Str(d["message"]));notice.Text=Str(d["message"]);notice.Foreground=Muted;return;}
            if(type=="config") {
                syncing=true;try {settings=Dict(d["settings"]);mapping=Dict(d["mapping"]);
                    foreach(var kv in sliders)kv.Value.Value=Num(settings[kv.Key]);
                    foreach(var k in new[]{"centering","engine","vibration_mode"})SetCombo(k,Str(settings[k]));invert.IsChecked=Convert.ToBoolean(settings["invert"]);
                    var ax=Dict(mapping["axes"]);foreach(var k in new[]{"wheel","gas","brake"})SetCombo("axis_"+k,Str(ax[k]));
                    foreach(ComboBoxItem item in deviceBox.Items)if(Str(item.Tag)==Str(settings["device"]))deviceBox.SelectedItem=item;
                    string selected=Str(profiles.SelectedItem);profiles.Items.Clear();foreach(var p in Arr(d["profiles"]))profiles.Items.Add(Str(p));if(profiles.Items.Contains(selected))profiles.SelectedItem=selected;else if(profiles.Items.Count>0)profiles.SelectedIndex=0;
                    UpdateSelection();foreach(var kv in physical) {object v;kv.Value.ToolTip=Dict(mapping["buttons"]).TryGetValue(kv.Key.ToString(),out v)?Str(v):"Sin asignación";}
                }finally{syncing=false;}return;
            }
            if(type!="status")return;
            connected=Convert.ToBoolean(d["connected"]);running=Convert.ToBoolean(d["running"]);
            deviceText.Text=connected?Str(Dict(d["device"])["name"]):"Sin volante";deviceText.Foreground=connected?Mint:Muted;
            bridgeText.Text=running?"Activo · mando virtual":"Detenido";bridgeText.Foreground=running?Mint:Muted;
            bool force=Convert.ToBoolean(d["force"]), spring=Convert.ToBoolean(d["spring"]);
            forceText.Text=force?(spring?"Resorte + efectos":"Efectos disponibles")+" · "+Str(d["engine"]).ToUpper():"Sin efectos activos";forceText.Foreground=force?Mint:Muted;
            startButton.Content=running?"■  Detener puente":"▶  Iniciar puente";startButton.IsEnabled=connected||running;
            var report=Dict(d["report"]);double w=Num(report["wheel"])/32767.0;rotation.Angle=w*135;stick.X=w*10;wheelValue.Text=Math.Round(w*100)+" % · dirección";
            rightStick.X=report.ContainsKey("right_x")?Num(report["right_x"])/32768.0*5:0;
            rightStick.Y=report.ContainsKey("right_y")?-Num(report["right_y"])/32768.0*5:0;
            gasBar.Value=Num(report["gas"]);brakeBar.Value=Num(report["brake"]);gasValue.Text=Math.Round(gasBar.Value/255*100)+" %";brakeValue.Text=Math.Round(brakeBar.Value/255*100)+" %";
            var rumble=Arr(d["rumble"]);largeBar.Value=Num(rumble[0]);smallBar.Value=Num(rumble[1]);rumbleValue.Text="VIBRACIÓN RECIBIDA   "+rumble[0]+" / "+rumble[1];eventsText.Text=d["events"]+" eventos recibidos de Chiaki";
            var targets=new HashSet<string>(Arr(report["targets"]).Select(Str));if(Num(report["gas"])>0)targets.Add("TRIGGER_R2");if(Num(report["brake"])>0)targets.Add("TRIGGER_L2");
            foreach(var kv in padButtons){kv.Value.Background=targets.Contains(kv.Key)?Mint:Brush("#151D2B");kv.Value.Foreground=targets.Contains(kv.Key)?Brush("#10261F"):Ink;}
            var pressed=new HashSet<int>(Arr(report["buttons"]).Select(Num));foreach(var kv in physical){kv.Value.Background=pressed.Contains(kv.Key)?Mint:Brush("#252C3B");kv.Value.Foreground=pressed.Contains(kv.Key)?Brush("#10261F"):Ink;}
            string signature=json.Serialize(d["devices"]);if(signature!=deviceSignature && settings!=null) {deviceSignature=signature;syncing=true;try {deviceBox.Items.Clear();deviceBox.Items.Add(new ComboBoxItem {Content="Automático · Logitech G27",Tag=""});foreach(var v in Arr(d["devices"])) {var dev=Dict(v);deviceBox.Items.Add(new ComboBoxItem {Content=dev["id"]+" · "+dev["name"],Tag=Str(dev["id"])});}deviceBox.SelectedIndex=0;foreach(ComboBoxItem item in deviceBox.Items)if(Str(item.Tag)==Str(settings["device"]))deviceBox.SelectedItem=item;}finally{syncing=false;}}
        }catch(Exception e) {AddLog("Respuesta no válida: "+e.Message);}
    }
    void OnClosing(object sender,CancelEventArgs e) {
        FlushSettings();closing=true;
        if(worker!=null) {try {if(!worker.HasExited) {input.WriteLine("{\"cmd\":\"quit\"}");input.Flush();if(!worker.WaitForExit(2500))worker.Kill();}}catch{}worker.Dispose();}
    }
    [STAThread] public static void Main() {
        bool created;using(var mutex=new Mutex(true,"Local\\G27Studio.UI",out created)) {
            if(!created) {MessageBox.Show("G27 Studio ya está abierto.");return;}
            try {var app=new Application();app.Run(new Studio());}
            catch(Exception ex) {MessageBox.Show(ex.ToString(),"G27 Studio · Error");}
        }
    }
}
}
