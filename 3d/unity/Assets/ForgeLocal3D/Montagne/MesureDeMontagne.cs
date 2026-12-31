using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Forge.Pont;
using Unity.Profiling;
using UnityEngine;

namespace Forge.Montagne
{
    // Une vue à photographier et à chronométrer : où est l'œil, ce qu'il regarde, la saison. `trajet` : ce que l'œil parcourt pendant la
    // mesure, comme un joueur qui traverse la ville ; nul, il ne bouge pas. `vivante` : le temps du monde y court, et la ville bâtit.
    public struct VueDEssai
    {
        public string nom; public Vector3 oeil, vers, trajet; public float champ; public Saison saison; public bool vivante;
        public VueDEssai(string nom, Saison saison, Vector3 oeil, Vector3 vers, float champ) { this.nom = nom; this.saison = saison; this.oeil = oeil; this.vers = vers; this.champ = champ; trajet = Vector3.zero; vivante = false; }
    }

    // Une scène qui propose ses vues d'essai ; elle les rend quand elle est prête, nul avant. `AvecSonEcran` : elle se mesure avec ses feuillets, comme on la joue. `Compte` : ce qu'elle
    // dessine, au bout de la ligne de chaque vue ; nul, les passants d'une ville.
    public interface IVuesDEssai { IReadOnlyList<VueDEssai> Vues(); bool AvecSonEcran => false; string Compte() => null; }

    // La preuve par le jeu construit : lancé avec `-forgeMesureMontagne <dossier>`, il tient tour à tour chaque vue d'essai de sa
    // scène, compte les images sans synchronisation verticale, photographie ce qu'il montre, écrit `mesure.txt` puis se ferme. Il
    // photographie sa propre image, jamais l'écran. Sans l'argument, rien n'existe.
    public sealed class MesureDeMontagne : MonoBehaviour
    {
        public const string ARGUMENT = "-forgeMesureMontagne";
        const float ELAN = 1.5f, DUREE = 4, DUREE_VIVANTE = 20, ATTENTE = 240;
        public const float VUE = ELAN + DUREE; // en secondes : ce que dure une vue, photographiée à la fin
        string dossier; bool? devant;

        void OnApplicationFocus(bool gagne) => devant = gagne;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void AuLancement()
        {
            var a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, ARGUMENT);
            if (i < 0 || i + 1 >= a.Length) return;
            SaisonDeLaCite.Suspendues = true; // chaque vue pose la sienne
            var o = new GameObject("Mesure de la montagne"); DontDestroyOnLoad(o); o.AddComponent<MesureDeMontagne>().dossier = a[i + 1];
        }

        IEnumerator Start()
        {
            Directory.CreateDirectory(dossier);
            Application.runInBackground = true;
            double debut = Time.realtimeSinceStartupAsDouble; IReadOnlyList<VueDEssai> vues = null; IVuesDEssai scene = null; VilleDeMontagne ville = null;
            while (vues == null && Time.realtimeSinceStartupAsDouble - debut < ATTENTE)
            {
                yield return null;
                ville = FindFirstObjectByType<VilleDeMontagne>();
                foreach (var m in FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None)) if (m is IVuesDEssai v && v.Vues() is IReadOnlyList<VueDEssai> siennes) { scene = v; vues = siennes; break; }
            }
            if (vues == null || vues.Count == 0 || ville == null) { File.WriteAllText(Path.Combine(dossier, "mesure.txt"), "MESURE : aucune vue d'essai après " + ATTENTE + " s\n"); Application.Quit(3); yield break; }
            var camera = ville.vue; var promeneur = camera.GetComponent<PromeneurDeMontagne>(); if (promeneur != null) promeneur.automatique = true;
            var libre = camera.GetComponent<CameraDeLaCite>(); if (libre != null) libre.automatique = true; if (!scene.AvecSonEcran) foreach (var toile in FindObjectsByType<Canvas>(FindObjectsSortMode.None)) toile.enabled = false; // la ville seule, sans ses feuillets
            var texte = new StringBuilder("MESURE DE LA MONTAGNE ; " + Screen.width + " × " + Screen.height + " ; " + SystemInfo.graphicsDeviceName + " ; " + SystemInfo.processorType + "\n");
            int synchro = QualitySettings.vSyncCount; QualitySettings.vSyncCount = 0; Application.targetFrameRate = -1;
            using (var appels = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Draw Calls Count"))
            using (var passes = ProfilerRecorder.StartNew(ProfilerCategory.Render, "SetPass Calls Count"))
            using (var triangles = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Triangles Count"))
                foreach (var v in vues)
                {
                    ville.Ambiance.Appliquer(v.saison); SaisonDeLaCite.Suspendues = !v.vivante; float duree = v.vivante ? DUREE_VIVANTE : DUREE;
                    camera.transform.position = v.oeil; camera.transform.LookAt(v.vers); camera.fieldOfView = v.champ;
                    var ms = new List<float>(2048); double a = 0, p = 0, t = 0; int n = 0; bool? premier = devant; double depart = Time.realtimeSinceStartupAsDouble;
                    while (Time.realtimeSinceStartupAsDouble - depart < ELAN + duree)
                    {
                        yield return null;
                        camera.transform.position = v.oeil + v.trajet * (float)((Time.realtimeSinceStartupAsDouble - depart) / (ELAN + duree));
                        if (Time.realtimeSinceStartupAsDouble - depart < ELAN) continue;
                        ms.Add(Time.unscaledDeltaTime * 1000); if (devant == false) premier = false;
                        if (appels.Valid && passes.Valid && triangles.Valid) { a += appels.LastValue; p += passes.LastValue; t += triangles.LastValue; n++; }
                    }
                    var foule = FindFirstObjectByType<FouleDeMontagne>(); string gens = scene.Compte() ?? (foule == null ? "" : " ; passants dessinés " + foule.Vus);
                    texte.AppendLine(MesureDImages.Ligne(v.nom, false, premier, MesureDImages.Resumer(ms), n > 0 ? a / n : -1, n > 0 ? p / n : -1, n > 0 ? t / n : -1) + gens);
                    ScreenCapture.CaptureScreenshot(Path.Combine(dossier, v.nom + ".png"));
                    for (int i = 0; i < 3; i++) yield return null;
                }
            QualitySettings.vSyncCount = synchro;
            File.WriteAllText(Path.Combine(dossier, "mesure.txt"), texte.ToString(), new UTF8Encoding(false));
            Debug.Log("MESURE écrite : " + dossier);
            Application.Quit();
        }
    }
}
