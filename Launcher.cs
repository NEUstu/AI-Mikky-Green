using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("AI Mikky Green")]
[assembly: AssemblyProduct("AI Mikky Green")]
[assembly: AssemblyDescription("本地语音与视频工作室")]
[assembly: AssemblyVersion("5.0.0.0")]
[assembly: AssemblyFileVersion("5.0.0.0")]

internal static class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        bool test = Array.IndexOf(args, "--self-test") >= 0;
        try
        {
            if (test)
            {
                var utf8 = new System.Text.UTF8Encoding(false);
                Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), utf8) { AutoFlush = true });
                Console.SetError(new StreamWriter(Console.OpenStandardError(), utf8) { AutoFlush = true });
            }
            string root = AppDomain.CurrentDomain.BaseDirectory;
            Directory.SetCurrentDirectory(root);
            string home = root;
            string work = Path.Combine(root, "app");
            if (!File.Exists(Path.Combine(work, "studio.py"))) work=root;
            if (!Directory.Exists(Path.Combine(root, "runtime")))
                home = Environment.GetEnvironmentVariable("MAMBO_HOME") ?? root;
            string python = Path.Combine(home, "runtime", test ? "python.exe" : "pythonw.exe");
            string script = Path.Combine(work, "studio.py");
            if (!File.Exists(python))
                throw new FileNotFoundException("未找到运行环境，请将下载的便携版完整解压。\n" + python
                    + "\n\n如果使用源码，可将 MAMBO_HOME 指向含有 runtime 的 MamboTTS 目录。");
            if (!File.Exists(script))
                throw new FileNotFoundException("缺少 " + script + "\n请把启动程序保留在完整的软件目录内。");
            var info = new ProcessStartInfo
            {
                FileName = python,
                Arguments = "-B \"" + script + "\"" + (test ? " --self-test" : ""),
                WorkingDirectory = work,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = test,
                RedirectStandardError = test
            };
            if (!String.Equals(root,home)) info.EnvironmentVariables["MAMBO_HOME"] = home;
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
            if (test)
            {
                info.EnvironmentVariables["QT_QPA_PLATFORM"] = "offscreen";
                info.StandardOutputEncoding = System.Text.Encoding.UTF8;
                info.StandardErrorEncoding = System.Text.Encoding.UTF8;
            }
            using (var app = new Process { StartInfo = info })
            {
                if (!app.Start()) throw new InvalidOperationException("未能启动语音工作室。");
                if (!test) return 0;
                app.OutputDataReceived += (s, e) => { if (e.Data != null) Console.Out.WriteLine(e.Data); };
                app.ErrorDataReceived += (s, e) => { if (e.Data != null) Console.Error.WriteLine(e.Data); };
                app.BeginOutputReadLine();
                app.BeginErrorReadLine();
                app.WaitForExit();
                return app.ExitCode;
            }
        }
        catch (Exception ex)
        {
            if (test) Console.Error.WriteLine(ex.Message);
            else MessageBox.Show(ex.Message, "AI Mikky Green", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
