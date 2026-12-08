using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows.Forms;

internal static class CapJongLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        bool owned;
        using (var mutex = new Mutex(true, @"Local\CapJongDesktopLauncher", out owned))
        {
            if (!owned) { MessageBox.Show("CapJong 已在运行。", "CapJong"); return 0; }
            try
            {
                string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
                string python = @"D:\CapJongData\venv\Scripts\python.exe";
                string script = Path.Combine(root, "tools", "desktop_launcher.py");
                if (!File.Exists(python) || !File.Exists(script))
                    throw new InvalidOperationException("未找到本机 Python 环境或项目文件，请保留 EXE 在项目 release 文件夹内。");
                bool check = Array.IndexOf(args, "--check") >= 0;
                var start = new ProcessStartInfo(python, "\"" + script + "\"" + (check ? " --check" : ""));
                start.WorkingDirectory = root;
                start.UseShellExecute = false;
                start.CreateNoWindow = true;
                start.RedirectStandardError = true;
                // Leave stdout unredirected to avoid pipe-buffer deadlocks.
                using (var process = Process.Start(start))
                {
                    string error = process.StandardError.ReadToEnd();
                    process.WaitForExit();
                    if (process.ExitCode != 0)
                    {
                        if (error.Length > 1600) error = error.Substring(error.Length - 1600);
                        throw new InvalidOperationException("启动失败。日志：D:\\CapJongData\\logs\\launcher.log\n" + error);
                    }
                    return process.ExitCode;
                }
            }
            catch (Exception error)
            {
                MessageBox.Show(error.Message, "CapJong", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
            finally { mutex.ReleaseMutex(); }
        }
    }
}
