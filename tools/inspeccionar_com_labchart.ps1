# Inspección SOLO DE LECTURA de la interfaz COM de LabChart 7 (ADIChart.Application / Document).
# Lee la biblioteca de tipos incrustada en LabChart7.exe como datos (LoadTypeLibEx, REGKIND_NONE): no ejecuta
# LabChart, no lo registra, no abre documentos. Escribe la lista de objetos y métodos en un archivo de texto.
# Sirve para decidir si Señalidor puede leer .adicht a través de LabChart (vía oficial) en una versión futura.
# Uso (lo ejecuta el investigador; el entorno de desarrollo no lo ejecutó):
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\inspeccionar_com_labchart.ps1 -Out labchart_com.txt
param([string]$Path = "C:\Program Files (x86)\ADInstruments\LabChart7\LabChart7.exe", [string]$Out)
# Lee la biblioteca de tipos COM incrustada en un ejecutable SIN ejecutarlo (LoadTypeLibEx, REGKIND_NONE).
$src = @"
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using TYPEDESC = System.Runtime.InteropServices.ComTypes.TYPEDESC;
using TYPEATTR = System.Runtime.InteropServices.ComTypes.TYPEATTR;
using FUNCDESC = System.Runtime.InteropServices.ComTypes.FUNCDESC;
using ELEMDESC = System.Runtime.InteropServices.ComTypes.ELEMDESC;
using VARDESC = System.Runtime.InteropServices.ComTypes.VARDESC;
public static class TLDump {
  [DllImport("oleaut32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void LoadTypeLibEx(string file, int regkind, out ITypeLib tl);
  static string TypeName(ITypeInfo ti, TYPEDESC td) {
    VarEnum vt = (VarEnum)td.vt;
    if (vt == VarEnum.VT_PTR) { TYPEDESC inner = (TYPEDESC)Marshal.PtrToStructure(td.lpValue, typeof(TYPEDESC)); return TypeName(ti, inner) + "*"; }
    if (vt == VarEnum.VT_SAFEARRAY) { TYPEDESC inner = (TYPEDESC)Marshal.PtrToStructure(td.lpValue, typeof(TYPEDESC)); return "SAFEARRAY(" + TypeName(ti, inner) + ")"; }
    if (vt == VarEnum.VT_USERDEFINED) { ITypeInfo r; ti.GetRefTypeInfo((int)td.lpValue.ToInt64(), out r); string n, d, h; int c; r.GetDocumentation(-1, out n, out d, out c, out h); return n; }
    return vt.ToString().Replace("VT_", "");
  }
  public static string Dump(string path) {
    ITypeLib tl; LoadTypeLibEx(path, 2, out tl);
    var sb = new StringBuilder();
    int n = tl.GetTypeInfoCount();
    for (int i = 0; i < n; i++) {
      ITypeInfo ti; tl.GetTypeInfo(i, out ti);
      string name, doc, hf; int hc; ti.GetDocumentation(-1, out name, out doc, out hc, out hf);
      IntPtr pa; ti.GetTypeAttr(out pa);
      TYPEATTR ta = (TYPEATTR)Marshal.PtrToStructure(pa, typeof(TYPEATTR));
      sb.AppendLine(string.Format("== {0} [{1}] {2}", name, ta.typekind, doc));
      for (int f = 0; f < ta.cFuncs; f++) {
        IntPtr pf; ti.GetFuncDesc(f, out pf);
        FUNCDESC fd = (FUNCDESC)Marshal.PtrToStructure(pf, typeof(FUNCDESC));
        string[] names = new string[fd.cParams + 1]; int got;
        ti.GetNames(fd.memid, names, names.Length, out got);
        string fdoc, fh; int fc; string fn; ti.GetDocumentation(fd.memid, out fn, out fdoc, out fc, out fh);
        var ps = new StringBuilder();
        int sz = Marshal.SizeOf(typeof(ELEMDESC));
        for (int p = 0; p < fd.cParams; p++) {
          ELEMDESC ed = (ELEMDESC)Marshal.PtrToStructure(new IntPtr(fd.lprgelemdescParam.ToInt64() + p * sz), typeof(ELEMDESC));
          if (p > 0) ps.Append(", ");
          ps.Append(TypeName(ti, ed.tdesc) + " " + (p + 1 < got ? names[p + 1] : "?"));
        }
        sb.AppendLine(string.Format("   {0} {1}({2}) [{3}] {4}", TypeName(ti, fd.elemdescFunc.tdesc), names[0], ps, fd.invkind, fdoc));
        ti.ReleaseFuncDesc(pf);
      }
      for (int v = 0; v < ta.cVars; v++) {
        IntPtr pv; ti.GetVarDesc(v, out pv);
        VARDESC vd = (VARDESC)Marshal.PtrToStructure(pv, typeof(VARDESC));
        string[] vn = new string[1]; int g; ti.GetNames(vd.memid, vn, 1, out g);
        sb.AppendLine("   var " + vn[0]);
        ti.ReleaseVarDesc(pv);
      }
      ti.ReleaseTypeAttr(pa);
    }
    return sb.ToString();
  }
}
"@
Add-Type -TypeDefinition $src -Language CSharp
$txt = [TLDump]::Dump($Path)
if ($Out) { $txt | Out-File -Encoding utf8 $Out } else { $txt }
