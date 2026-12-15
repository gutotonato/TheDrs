using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;

[InitializeOnLoad]
public static class TheDrsWebBuild
{
    private const string OutputPath = "Builds/Web";

    static TheDrsWebBuild()
    {
        if (PlayerSettings.insecureHttpOption != InsecureHttpOption.AlwaysAllowed)
        {
            PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;
        }
    }

    [MenuItem("The Drs/Exportar para Web")]
    public static void Build()
    {
        if (!BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.WebGL, BuildTarget.WebGL))
        {
            throw new BuildFailedException("Instale Web Build Support para esta versão da Unity.");
        }
        if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.WebGL)
        {
            throw new BuildFailedException("Ative a plataforma Web em File > Build Profiles e execute a exportação novamente.");
        }

        string[] scenes = EditorBuildSettings.scenes.Where(scene => scene.enabled).Select(scene => scene.path).ToArray();
        if (scenes.Length == 0)
        {
            throw new BuildFailedException("Adicione a cena da corrida à lista de cenas da build.");
        }

        Directory.CreateDirectory(OutputPath);
        PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;
        WebGLCompressionFormat compression = PlayerSettings.WebGL.compressionFormat;
        try
        {
            PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled;
            BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = scenes,
                locationPathName = OutputPath,
                target = BuildTarget.WebGL,
            });
            if (report.summary.result != BuildResult.Succeeded)
            {
                throw new BuildFailedException("Falha na exportação Web: " + report.summary.result);
            }
            UnityEngine.Debug.Log("TheDrs exportado para " + Path.GetFullPath(OutputPath));
        }
        finally
        {
            PlayerSettings.WebGL.compressionFormat = compression;
        }
    }
}
