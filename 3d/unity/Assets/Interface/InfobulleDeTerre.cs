using System;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Forge.Interface
{
    // Près du curseur, le lieu survolé comme Europa dit une province : son pays, son nom, ses habitants, son seigneur (`DossierTerritoire`), puis ce que l'écran y
    // ajoute (`Completer`) : ce que montre le mode de la carte, les armées, les alertes de cette terre. Une armée sous la souris passe devant la terre qui la porte
    // (`DeLArmee`), et le signe d'une bataille devant tout (`DeLaBataille`). LateUpdate suit SurvolDeCarte.
    // Le détail d'une terre se lit dans sa page, d'un clic (`PageDeProvince`).
    public sealed class InfobulleDeTerre : MonoBehaviour
    {
        public const double PERIODE_S = 2;
        public bool automatique; public LectureDossier Lecture { get; set; }
        // Les terres de `/terres`, nulles tant qu'elles ne sont pas lues.
        public Func<TerresDeLaCarte> Terres { get; set; }
        // Ce que l'écran ajoute à un lieu, terre et rang ; et le numéro qui change quand ces ajouts changent.
        public Action<Bulle, long, long> Completer { get; set; } public Func<int> Version { get; set; }
        // L'armée sous la souris, nulle sans elle, et ce qu'on en dit.
        public Func<ArmeeLue> Armee { get; set; } public Func<ArmeeLue, Bulle> DeLArmee { get; set; }
        // La bataille dont la souris touche le signe, nulle sans elle, et ce qu'on en dit.
        public Func<EngagementLu> Bataille { get; set; } public Func<EngagementLu, Bulle> DeLaBataille { get; set; }
        // Ce qui se montre ; nul hors de toute terre.
        public Bulle Montree { get; private set; } public string TexteAffiche => Montree?.EnTexte;
        Canvas toile; Func<CelluleDeCarte> survolee; Func<long> rangSurvole; double prochaine; (long cellule, long rang, DocumentDuMonde document, string erreur, TerresDeLaCarte terres, int version)? dite; (object quoi, int version)? diteDevant;

        // `rang` : le rang du lieu survolé dans sa terre (0, le bourg, s'il manque).
        public void Initialiser(Canvas toile, LectureDossier lecture, Func<CelluleDeCarte> survolee, Func<long> rang = null, Func<TerresDeLaCarte> terres = null, Action<Bulle, long, long> completer = null, Func<int> version = null)
        { this.toile = toile; Lecture = lecture; this.survolee = survolee; rangSurvole = rang; Terres = terres; Completer = completer; Version = version; }

        public void Pas(Vector2 point, CelluleDeCarte terre, double maintenant, long rang = 0, ArmeeLue armee = null, EngagementLu bataille = null)
        {
            if (bataille != null && DeLaBataille != null) { Devant(bataille, () => DeLaBataille(bataille), point); return; } if (armee != null && DeLArmee != null) { Devant(armee, () => DeLArmee(armee), point); return; }
            diteDevant = null; if (terre == null) { if (Montree != null) Infobulle.Cacher(toile, Montree); Montree = null; dite = null; return; }
            string chemin = "/lieu?cell=" + terre.CellId;
            if (!Lecture.EnCours && (Lecture.Cle != chemin || maintenant >= prochaine)) { _ = Lecture.Actualiser(chemin); prochaine = maintenant + PERIODE_S; }
            bool meme = Lecture.Cle == chemin; var voulue = (terre.CellId, rang, meme ? Lecture.Document : null, meme ? Lecture.Erreur : null, Terres?.Invoke(), Version?.Invoke() ?? 0);
            if (dite == null || !dite.Value.Equals(voulue))
            {
                dite = voulue; Montree = DossierTerritoire.Dire(voulue.Item4, voulue.Item3, voulue.Item5, terre.CellId, rang); Completer?.Invoke(Montree, terre.CellId, rang);
            }
            Infobulle.Montrer(toile, Montree, point);
        }

        // Ce qui passe devant la terre ne se redit que s'il change, ou si l'écran a autre chose à en dire.
        void Devant(object quoi, Func<Bulle> dire, Vector2 point) { (object, int)? neuve = (quoi, Version?.Invoke() ?? 0); if (!neuve.Equals(diteDevant)) { diteDevant = neuve; dite = null; Montree = dire(); } Infobulle.Montrer(toile, Montree, point); }

        void LateUpdate()
        {
            if (automatique || Mouse.current == null) return;
            var terre = survolee();
            Pas(Mouse.current.position.ReadValue(), terre, Time.realtimeSinceStartupAsDouble, terre != null && rangSurvole != null ? rangSurvole() : 0, terre == null ? null : Armee?.Invoke(), Bataille?.Invoke());
        }
        void OnDisable() { if (Montree != null && toile != null) Infobulle.Cacher(toile, Montree); Montree = null; dite = null; diteDevant = null; }
    }
}
