using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

[assembly: AssemblyTitle("AI Mikky Green")]
[assembly: AssemblyProduct("AI Mikky Green")]
[assembly: AssemblyDescription("AI 明前奶绿 · 便携工作室")]
[assembly: AssemblyVersion("5.0.0.0")]
[assembly: AssemblyFileVersion("5.0.0.0")]

internal static class Portable
{
    const string Name = "AI Mikky Green";
    const string Inner = Name + ".exe";
    static readonly string Root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
    static readonly string Home = Path.Combine(Root, "Studio");
    static readonly string[] Checks = { Inner, "Stage.exe", @"runtime\pythonw.exe",
        @"runtime\python.exe", @"app\studio.py", @"app\assets\welcome.wav", @"app\assets\Mikky.glb" };
    static Form splash;
    static Label caption;
    static ProgressBar progress;
    static bool cancel;

    static void ShowWindow()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        splash = new Form {
            Text = Name, Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath),
            StartPosition = FormStartPosition.CenterScreen,
            ClientSize = new Size(446, 140), BackColor = Color.FromArgb(252, 250, 243),
            Font = new Font("Microsoft YaHei UI", 10), FormBorderStyle = FormBorderStyle.FixedDialog,
            MaximizeBox = false, MinimizeBox = false
        };
        splash.Controls.Add(new Label { Text = "AI Mikky Green", Location = new Point(22, 17),
            ForeColor = Color.FromArgb(78, 95, 49), AutoSize = true,
            Font = new Font("Segoe UI", 15, FontStyle.Bold) });
        caption = new Label { Location = new Point(22, 61), Size = new Size(408, 26),
            ForeColor = Color.FromArgb(71, 62, 55) };
        progress = new ProgressBar { Location = new Point(26, 98), Size = new Size(394, 10),
            Minimum = 0, Maximum = 100, Style = ProgressBarStyle.Continuous };
        splash.Controls.Add(caption);
        splash.Controls.Add(progress);
        splash.FormClosing += (s, e) => { cancel = true; };
        splash.Show();
    }

    static void Status(string message, int percent)
    {
        if (splash == null) return;
        caption.Text = message;
        progress.Value = percent;
        Application.DoEvents();
        if (cancel) throw new OperationCanceledException();
    }

    static string Digest(SHA256 hash, byte[] data, int start, int count)
    {
        return BitConverter.ToString(hash.ComputeHash(data, start, count)).Replace("-", "").ToLowerInvariant();
    }

    static byte[] Verify()
    {
        byte[] buffer = new byte[Blocks.Total];
        using (var sha = SHA256.Create())
        {
            for (int i = 0; i < Blocks.Hashes.Length; i++)
            {
                string file = "desktop." + (i+1).ToString("D3");
                string path = Path.Combine(Root, "payload", file);
                Status("正在校验桌面文件     " + (i+1) + " / " + Blocks.Hashes.Length, 25*i/Blocks.Hashes.Length);
                int start = i*Blocks.Size;
                int count = Math.Min(Blocks.Size, buffer.Length - start);
                if (!File.Exists(path)) throw new FileNotFoundException("缺少 payload\\" + file + "。请完整解压下载的 ZIP。");
                using (var f = File.OpenRead(path))
                {
                    if (f.Length != count) throw new InvalidDataException(file + " 长度异常，请重新下载便携版。");
                    for (int done = 0; done < count; )
                    {
                        int n = f.Read(buffer, start + done, count - done);
                        if (n == 0) throw new EndOfStreamException(file + " 读取失败。");
                        done += n;
                    }
                }
                if (!String.Equals(Digest(sha, buffer, start, count), Blocks.Hashes[i], StringComparison.Ordinal))
                    throw new InvalidDataException(file + " 校验失败。请重新下载便携版。");
            }
            if (Digest(sha, buffer, 0, buffer.Length) != Blocks.Whole)
                throw new InvalidDataException("完整安装包校验失败，未写入程序文件。");
        }
        return buffer;
    }

    static void Check(string folder)
    {
        foreach (string file in Checks)
            if (!File.Exists(Path.Combine(folder, file)))
                throw new InvalidDataException("工作室缺少 " + file + "。\n请重新解压到空目录。若已有作品，请保留原文件夹。");
    }

    static void Prepare(byte[] bytes)
    {
        string stage = Path.GetFullPath(Path.Combine(Root, ".prepare-" + Guid.NewGuid().ToString("N").Substring(0, 12)));
        if (!stage.StartsWith(Root, StringComparison.OrdinalIgnoreCase) || Directory.Exists(stage))
            throw new IOException("无法创建临时目录。");
        Directory.CreateDirectory(stage);
        try
        {
            string prefix = stage + Path.DirectorySeparatorChar;
            using (var stream = new MemoryStream(bytes, false))
            using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
            {
                int total = zip.Entries.Count, index = 0;
                foreach (var entry in zip.Entries)
                {
                    if (index % 24 == 0)
                        Status("首次启动，正在准备工作室     " + index + " / " + total, 25 + 73*index/total);
                    index++;
                    if (!entry.FullName.StartsWith(Name + "/", StringComparison.Ordinal) || entry.FullName.Contains(":"))
                        throw new InvalidDataException("压缩包目录异常。");
                    string rel = entry.FullName.Substring(Name.Length + 1).Replace('/', Path.DirectorySeparatorChar);
                    if (String.IsNullOrEmpty(rel)) continue;
                    string file = Path.GetFullPath(Path.Combine(stage, rel));
                    if (!file.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("无效的文件路径。");
                    if (entry.Name == "") { Directory.CreateDirectory(file); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (Stream input = entry.Open())
                    using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    {
                        input.CopyTo(output);
                        if (output.Length != entry.Length) throw new InvalidDataException("文件不完整  " + rel);
                    }
                }
            }
            Check(stage);
            Status("正在打开工作室…", 100);
            Directory.Move(stage, Home);
        }
        finally
        {
            // Only the unique, newly created scratch directory can be discarded.
            if (Directory.Exists(stage) && Path.GetDirectoryName(stage).TrimEnd('\\').Equals(Root.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)
                && Path.GetFileName(stage).StartsWith(".prepare-", StringComparison.Ordinal))
            {
                try { Directory.Delete(stage, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            }
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool test = Array.IndexOf(args, "--self-test") >= 0;
        bool verify = Array.IndexOf(args, "--verify") >= 0;
        bool quiet = test || verify;
        try
        {
            if (verify) { Verify(); return 0; }
            if (!Directory.Exists(Home))
            {
                if (!quiet) ShowWindow();
                using (var gate = new FileStream(Path.Combine(Root, ".preparing"), FileMode.CreateNew,
                    FileAccess.ReadWrite, FileShare.None, 256, FileOptions.DeleteOnClose))
                {
                    if (!Directory.Exists(Home)) Prepare(Verify());
                }
            }
            Check(Home);
            using (var app = Process.Start(new ProcessStartInfo {
                FileName = Path.Combine(Home, Inner), WorkingDirectory = Home,
                Arguments = test ? "--self-test" : "", UseShellExecute = false, CreateNoWindow = true
            }))
            {
                if (app == null) throw new InvalidOperationException("启动失败。");
                if (test) { app.WaitForExit(); return app.ExitCode; }
            }
            return 0;
        }
        catch (OperationCanceledException) { return 2; }
        catch (Exception e)
        {
            string detail = e.Message;
            if (e is PathTooLongException) detail = "路径太长。请解压到较短的目录，例如 D:\\Mikky。";
            if (e is UnauthorizedAccessException) detail = "请先将 ZIP 完整解压到有写入权限的文件夹。";
            if (!quiet) MessageBox.Show(detail, Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            else
            {
                using (var s = new StreamWriter(Console.OpenStandardError(), new System.Text.UTF8Encoding(false)))
                    s.WriteLine(detail);
            }
            return 1;
        }
        finally { if (splash != null) splash.Dispose(); }
    }
}
