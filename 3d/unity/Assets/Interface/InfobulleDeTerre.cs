using System; using System.Collections.Generic; using System.Linq; using Forge.Pont; using UnityEngine; using UnityEngine.InputSystem; using UnityEngine.UI;

namespace Forge.Interface
{
    // Près du curseur, le lieu survolé comme Europa dit une province : son pays d'abord, sur une ligne (`/terres` : nom, suzerain ou ensemble,
    // habitants du pays ; ou la terre sans État qu'on ne joue pas), puis le lieu et ses habitants, sa province, les pays qui la partagent et ses
    // habitants, et son seigneur en dernier (`/lieu`), les lignes mêmes de la fiche (`DossierTerritoire`). LateUpdate suit SurvolDeCarte.
    // Ce qui modifie la terre se lit dans son panneau, d'un clic (`PanneauDeProvince`).
    public sealed class InfobulleDeTerre : MonoBehaviour
    {
        public const double PERIODE_S = 2;
        public bool automatique; public LectureDossier Lecture { get; set; } public string TexteAffiche { get; private set; }
        // Les terres de `/terres`, nulles tant qu'elles ne sont pas lues.
        public Func<TerresDeLaCarte> Terres { get; set; }
        Canvas toile; Func<CelluleDeCarte> survolee; Func<long> rangSurvole; double prochaine; long? cellule, rangDit; DocumentDuMonde document; TerresDeLaCarte terresDites; string erreur, texte;

        // La ligne du pays du lieu de ce rang, puis celles du lieu, de sa province et de son seigneur ; rien n'est compté ici.
        public static string Decrire(string erreur, DocumentDuMonde document, TerresDeLaCarte terres, long cellule, long rang)
            => string.Join("\n", DossierTerritoire.LignesDuPays(terres, cellule, rang).Concat(DossierTerritoire.LignesDuLieu(erreur, document, terres, cellule, rang)));

        // `rang` : le rang du lieu survolé dans sa terre (0, le bourg, s'il manque) ; `terres` : les terres de `/terres`.
        public void Initialiser(Canvas toile, LectureDossier lecture, Func<CelluleDeCarte> survolee, Func<long> rang = null, Func<TerresDeLaCarte> terres = null)
        { this.toile = toile; Lecture = lecture; this.survolee = survolee; rangSurvole = rang; Terres = terres; }

        public void Pas(Vector2 point, CelluleDeCarte terre, double maintenant, long rang = 0)
        {
            if (terre == null)
            {
                var feuillet = TexteAffiche != null ? toile.transform.Find("Infobulle") : null;
                var ecrit = feuillet != null && feuillet.gameObject.activeInHierarchy ? feuillet.GetComponentInChildren<Text>(true) : null;
                if (ecrit != null && ecrit.text == TexteAffiche) Infobulle.Cacher(toile);
                TexteAffiche = null; return;
            }
            string chemin = "/lieu?cell=" + terre.CellId;
            if (!Lecture.EnCours && (Lecture.Cle != chemin || maintenant >= prochaine)) { _ = Lecture.Actualiser(chemin); prochaine = maintenant + PERIODE_S; }
            bool meme = Lecture.Cle == chemin; var lu = meme ? Lecture.Document : null; string faute = meme ? Lecture.Erreur : null;
            var terres = Terres?.Invoke();
            if (cellule != terre.CellId || rangDit != rang || document != lu || erreur != faute || terresDites != terres)
            {
                cellule = terre.CellId; rangDit = rang; document = lu; erreur = faute; terresDites = terres;
                texte = Decrire(faute, lu, terres, terre.CellId, rang);
            }
            TexteAffiche = texte; Infobulle.Montrer(toile, TexteAffiche, point);
        }

        void LateUpdate()
        {
            if (automatique || Mouse.current == null) return;
            var terre = survolee();
            Pas(Mouse.current.position.ReadValue(), terre, Time.realtimeSinceStartupAsDouble, terre != null && rangSurvole != null ? rangSurvole() : 0);
        }
    }
}
