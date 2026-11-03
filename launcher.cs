// PatternAI launcher: a tiny exe so the app has the PatternAI icon in Explorer.
// setup.bat compiles it (csc ships with Windows) with assets\patternai.ico as its icon.
// It only starts PatternAI.bat from its own folder.
using System;
using System.Diagnostics;
using System.IO;

class PatternAILauncher
{
    static void Main()
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string bat = Path.Combine(dir, "PatternAI.bat");
        if (!File.Exists(bat)) return;
        ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c \"\"" + bat + "\"\"");
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = false;
        Process.Start(psi);
    }
}
