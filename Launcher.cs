using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("奶绿花间电台")]
[assembly: AssemblyProduct("奶绿花间电台")]
[assembly: AssemblyDescription("本地语音与视频工作室")]
[assembly: AssemblyVersion("4.0.0.0")]
[assembly: AssemblyFileVersion("4.0.0.0")]

internal static class Launcher
{
    const string DefaultHome = @"D:\MamboTTS-v2.0.0-portable\MamboTTS";
    const string HomeOption = "--mambo-home";

    static string FindHome(string[] args)
    {
        string home = Environment.GetEnvironmentVariable("MAMBO_HOME");
        for (int i = 0; i < args.Length; ++i)
        {
            if (args[i] == HomeOption)
            {
                if (++i >= args.Length || String.IsNullOrWhiteSpace(args[i]))
                    throw new ArgumentException("请在 --mambo-home 后指定 MamboTTS 所在目录。");
                home = args[i];
            }
            else if (args[i].StartsWith(HomeOption + "=", StringComparison.Ordinal))
                home = args[i].Substring(HomeOption.Length + 1);
        }
        if (String.IsNullOrWhiteSpace(home)) home = DefaultHome;
        return Path.GetFullPath(Environment.ExpandEnvironmentVariables(home.Trim().Trim('"')));
    }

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
            string home = FindHome(args);
            string python = Path.Combine(home, "runtime", "pythonw.exe");
            string script = Path.Combine(root, "studio.py");
            if (!File.Exists(python))
                throw new FileNotFoundException("找不到 MamboTTS 运行环境。\n" + python
                    + "\n\n请设置环境变量 MAMBO_HOME，指向含有 runtime 文件夹的 MamboTTS 目录。");
            if (!File.Exists(script))
                throw new FileNotFoundException("缺少 " + script + "\n请把启动程序保留在完整的软件目录内。");
            var info = new ProcessStartInfo
            {
                FileName = python,
                Arguments = "-B \"" + script + "\"" + (test ? " --self-test" : ""),
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = test,
                RedirectStandardError = test
            };
            info.EnvironmentVariables["MAMBO_HOME"] = home;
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
            else MessageBox.Show(ex.Message, "奶绿花间电台", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
