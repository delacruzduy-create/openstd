// Lanzador "OpenSTD Test.exe": hace lo mismo que INICIAR.bat, pero con ícono y nombre propios.
//
// 1. Pide permisos de administrador (hacen falta para leer los discos y reparar Windows).
//    Si el técnico dice que no, sigue igual sin permisos, como INICIAR.bat.
// 2. Abre el programa con el Python portable del pendrive (carpeta python\) en una consola
//    que no hay que cerrar. Si el programa termina con error, la consola queda abierta.
// 3. Si todavía no hay Python portable, abre INICIAR.bat, que se encarga de todo lo demás.
//
// Se compila con el csc.exe que trae Windows: scripts\compilar_lanzador.py
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Principal;
using System.Text;
using System.Windows.Forms;

static class Lanzador
{
    const string YA_PIDIO = "--openstd-ya-pidio-permisos";
    const string TITULO = "OpenSTD Test - no cerrar / do not close / nao fechar";

    [STAThread]
    static int Main(string[] args)
    {
        string carpeta = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        Directory.SetCurrentDirectory(carpeta);

        bool yaPidio = false;
        StringBuilder resto = new StringBuilder();
        foreach (string a in args)
        {
            if (a == YA_PIDIO) { yaPidio = true; continue; }
            resto.Append(' ').Append(Comillas(a));
        }

        string python = Path.Combine(carpeta, "python\\python.exe");
        if (!File.Exists(python))
        {
            string bat = Path.Combine(carpeta, "INICIAR.bat");
            if (!File.Exists(bat))
            {
                Aviso("No se encuentra INICIAR.bat: copiá la carpeta completa de OpenSTD Test.\n\n"
                    + "INICIAR.bat is missing: copy the whole OpenSTD Test folder.\n\n"
                    + "INICIAR.bat nao foi encontrado: copie a pasta inteira do OpenSTD Test.");
                return 1;
            }
            return Abrir("cmd.exe", "/c \"" + Comillas(bat) + resto + "\"", carpeta);
        }

        if (!EsAdministrador() && !yaPidio)
        {
            try
            {
                ProcessStartInfo elevado = new ProcessStartInfo(Assembly.GetEntryAssembly().Location, YA_PIDIO + resto);
                elevado.Verb = "runas";
                elevado.UseShellExecute = true;
                elevado.WorkingDirectory = carpeta;
                Process.Start(elevado);
                return 0;
            }
            catch (Win32Exception)
            {
                // El técnico no dio el permiso: el programa abre igual y el panel avisa qué queda sin hacer.
            }
        }

        Directory.CreateDirectory(Path.Combine(carpeta, "datos"));
        string comando = "title " + TITULO + " & " + Comillas(python) + " -m openstd" + resto + " || pause";
        return Abrir("cmd.exe", "/c \"" + comando + "\"", carpeta);
    }

    static int Abrir(string programa, string argumentos, string carpeta)
    {
        try
        {
            ProcessStartInfo p = new ProcessStartInfo(programa, argumentos);
            p.WorkingDirectory = carpeta;
            p.UseShellExecute = false;
            Process.Start(p);
            return 0;
        }
        catch (Exception e)
        {
            Aviso("No se pudo abrir OpenSTD Test / Could not start OpenSTD Test / Nao foi possivel abrir o OpenSTD Test:\n\n" + e.Message);
            return 1;
        }
    }

    static bool EsAdministrador()
    {
        try
        {
            return new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
        }
        catch (Exception)
        {
            return false;
        }
    }

    static string Comillas(string a)
    {
        if (a.Length > 0 && a.IndexOfAny(new char[] { ' ', '\t', '"', '&', '^', '|', '<', '>' }) < 0) return a;
        return "\"" + a.Replace("\"", "\\\"") + "\"";
    }

    static void Aviso(string texto)
    {
        MessageBox.Show(texto, "OpenSTD Test", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }
}
