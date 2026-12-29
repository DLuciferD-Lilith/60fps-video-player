// AkiciOynatici.exe: yanındaki taşınabilir Python ile oynatıcıyı başlatır (konsol penceresi açmadan).
// Derleme (Windows'ta hazır gelen .NET Framework derleyicisi; araclar/dagitim_hazirla.py yapar):
//   csc /target:winexe /win32icon:ui\uygulama_ikonu.ico /out:AkiciOynatici.exe kurulum\baslatici.cs
// pythonw_utf8.exe kullanılır: TensorRT-RTX, Türkçe karakterli yollarda yalnızca UTF-8 kod sayfasıyla çalışıyor.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

static class Baslatici
{
    [STAThread]
    static int Main(string[] args)
    {
        string kok = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(kok, "runtime", "vs", "pythonw_utf8.exe");
        string betik = Path.Combine(kok, "main.py");
        if (!File.Exists(python) || !File.Exists(betik))
        {
            bool turkce = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "tr";
            MessageBox.Show(turkce ? "Akıcı Oynatıcı dosyaları eksik. Lütfen programı yeniden kurun."
                                   : "60 FPS Video Player files are missing. Please reinstall the program.",
                            turkce ? "Akıcı Oynatıcı" : "60 FPS Video Player", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        var komut = new StringBuilder(Tirnak(betik));
        foreach (string a in args)
            komut.Append(' ').Append(Tirnak(a));
        var bilgi = new ProcessStartInfo(python, komut.ToString())
        {
            WorkingDirectory = kok,
            UseShellExecute = false,
        };
        Process.Start(bilgi);
        return 0;
    }

    // Windows komut satırı kurallarına göre tırnaklama (sondaki ters eğik çizgiler dahil)
    static string Tirnak(string s)
    {
        var b = new StringBuilder("\"");
        int egik = 0;
        foreach (char c in s)
        {
            if (c == '\\') { egik++; continue; }
            if (c == '"') { b.Append('\\', egik * 2 + 1); egik = 0; b.Append(c); continue; }
            b.Append('\\', egik); egik = 0; b.Append(c);
        }
        b.Append('\\', egik * 2).Append('"');
        return b.ToString();
    }
}
