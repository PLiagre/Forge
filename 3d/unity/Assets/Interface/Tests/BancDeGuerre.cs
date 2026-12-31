using System; using Object = UnityEngine.Object;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Threading;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Le banc des batailles et des sièges : l'écran du pays entier à un moment de guerre que le vrai service a rendu, sans carte ni service. Ce que l'écran demande au monde s'inscrit
    // dans l'ordre où il le demande ; ce que le joueur a réglé sur cette machine lui est rendu à la fin.
    public abstract class BancDeGuerre
    {
        protected const string SAVOIE = PartieFigee.SAVOIE, FRANCE = PartieFigee.FRANCE; protected const long CHAMBERY = PartieFigee.CHAMBERY, LYON = BatailleFigee.LYON;
        protected static readonly string[] IDENTIFIANTS = { SAVOIE, FRANCE, BatailleFigee.SEIGNEUR_DE_LYON, "personne-", "puissance-20", "10433", "10424" };
        const string CLE = "forge.batailles.mener"; bool regle; int mener; double instant; GuerresLues armees; static TerresDeLaCarte carte; readonly List<GameObject> aJeter = new List<GameObject>();

        protected EcranDuPays ecran;
        // Ce qui est parti vers le monde : chaque ordre par sa sorte et ses valeurs (« confier_bataille 0 vrai »), « achever 0 », « entrer 0 ». À part, qui commande les batailles : l'écran le dit de lui-même.
        protected readonly List<string> demandes = new List<string>(), commandements = new List<string>();
        // L'horloge que l'écran lit et règle, et la bataille qu'elle annonce.
        protected double? vitesse; protected long? annoncee; protected readonly List<double> reglees = new List<double>();
        // Ce que la carte dit des terres : d'abord celles de la partie figée.
        protected TerresDeLaCarte terres;
        // Ce que le monde répond.
        protected Func<string, RecuIntention> repondre; protected Func<long, Lecture<BatailleLue>> achever; protected Func<long, bool> entrer;

        [SetUp] public void Monter()
        {
            regle = PlayerPrefs.HasKey(CLE); mener = PlayerPrefs.GetInt(CLE, 1); PlayerPrefs.DeleteKey(CLE); Oublier(); demandes.Clear(); commandements.Clear(); reglees.Clear(); vitesse = 0; annoncee = null; instant = 1;
            repondre = _ => RecuIntention.AccepteeAu(60); achever = _ => Finie(BatailleLue.FINIE); entrer = _ => true; if (carte == null) carte = PartieFigee.Carte(); terres = carte;
        }
        [TearDown] public void Demonter()
        {
            foreach (var o in aJeter) if (o != null) Object.DestroyImmediate(o); aJeter.Clear(); ecran = null; Oublier(); if (regle) PlayerPrefs.SetInt(CLE, mener); else PlayerPrefs.DeleteKey(CLE);
        }
        // Ce qui s'est ouvert de lui-même se retient d'un écran à l'autre, et les touches du temps aussi : chaque test repart sans.
        static void Oublier() { FieldInfo Champ(string nom) => typeof(EcranDuPays).GetField(nom, BindingFlags.NonPublic | BindingFlags.Static); Champ("engagee").SetValue(null, null); ((HashSet<string>)Champ("ouvertes").GetValue(null)).Clear(); TouchesDuTemps.Detour = null; }
        protected static Lecture<BatailleLue> Finie(string etat) => Lecture<BatailleLue>.De(new BatailleLue { Etat = etat });

        // --- L'écran et le monde -------------------------------------------------------------------------------------------------------------------

        // Un écran neuf, sur ce moment du monde ; et l'écran d'une autre vue du même jeu, qui sait ce qui s'est déjà ouvert.
        protected EcranDuPays Ecran(string moment, Action<Dictionary<string, object>> changer = null) { Oublier(); return AutreVue(moment, changer); }
        protected EcranDuPays AutreVue(string moment, Action<Dictionary<string, object>> changer = null)
        {
            var temps = new ReglageDuTemps { JoursParSeconde = () => vitesse, Regler = v => { reglees.Add(v); vitesse = v; }, Bataille = () => annoncee };
            ecran = new EcranDuPays(null, null, temps, new Depot(json => { Inscrire(demandes, Dire(json)); return repondre(json); }, () => SAVOIE)); aJeter.Add(ecran.Objet);
            ecran.Etat.LireLeNom = PartieFigee.NomDuLieu; ecran.Vue.Regler(new Geste("Ma capitale", "Cabinet/centrer", () => { }, "Y ramène la carte.")); Monde(moment, changer); return ecran;
        }
        // Le monde en est là : l'écran le lira à sa prochaine image.
        protected void Monde(string moment, Action<Dictionary<string, object>> changer = null)
        {
            var partie = BatailleFigee.Partie(moment, changer); var s = partie.Service; s.Deposer = json => { Inscrire(commandements, Dire(json)); return repondre(json); };
            s.Achever = id => { Inscrire(demandes, "achever " + id); return achever(id); }; s.Entrer = id => { Inscrire(demandes, "entrer " + id); return entrer(id); }; ecran.Partie = PartieFigee.Lire(partie); armees = BatailleFigee.Armees(moment);
        }
        static void Inscrire(List<string> liste, string quoi) { lock (liste) liste.Add(quoi); }
        static string Dire(string json) { var o = LecteurJson.LireObjet(json); Assert.That(o["maison"], Is.EqualTo(SAVOIE)); return string.Join(" ", new[] { (string)o["type"] }.Concat(o.Where(p => p.Key != "type" && p.Key != "maison").Select(p => p.Value is bool b ? b ? "vrai" : "faux" : Convert.ToString(p.Value, CultureInfo.InvariantCulture)))); }

        // Une image du jeu : l'écran lit, puis se montre. Ce qui revient hors du fil principal se range sans attendre qu'Unity le rende.
        protected void Image() { var avant = SynchronizationContext.Current; SynchronizationContext.SetSynchronizationContext(null); try { ecran.Lire(instant += .001); ecran.Afficher(terres, armees); } finally { SynchronizationContext.SetSynchronizationContext(avant); } }
        protected void Images(int n = 10) { for (int i = 0; i < n; i++) { Image(); Thread.Sleep(3); } }
        protected void Attendre(Func<bool> pret) => PartieFigee.Attendre(() => { Image(); return pret(); });
        // Ce temps passe au monde, sans image entre deux.
        protected void Passer(double secondes) => instant += secondes;

        // --- Ce que l'écran montre et reçoit -------------------------------------------------------------------------------------------------------

        protected static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        protected static List<object> L(object o, string cle) => (List<object>)O(o)[cle];
        // La première bataille d'un moment figé, pour la retoucher.
        protected static Dictionary<string, object> LaBataille(Dictionary<string, object> moment) => O(L(moment["guerres"], "batailles")[0]);
        protected static void Cliquer(Transform racine, string nom) { var b = JugesDeLEcran.Commande(racine, nom); Assert.That(b.interactable, Is.True, "« " + nom + " » est éteint : " + b.GetComponent<Infobulle>().Phrase); b.onClick.Invoke(); }
        protected static bool Offerte(Transform racine, string nom) => racine.GetComponentsInChildren<Button>(false).Any(b => b.name == nom);
        // Une commande éteinte dit pourquoi.
        protected static void Eteinte(Transform racine, string nom, string raison) { var b = JugesDeLEcran.Commande(racine, nom); Assert.That(b.interactable, Is.False, "« " + nom + " » se laisse cliquer"); Assert.That(b.GetComponent<Infobulle>().Phrase, Does.Contain(raison), nom); }
        protected static string Bulle(Transform racine, string nom) => racine.GetComponentsInChildren<Infobulle>(false).First(i => i.name == nom).Phrase;
        // Les textes d'une ligne, de gauche à droite ; et ceux d'une rangée de chiffres, vides quand elle est cachée.
        protected static string[] Ligne(Transform racine, string nom) => DefautsDeLEcran.Textes(racine).Where(t => t.transform.parent.name == nom).OrderBy(t => t.rectTransform.anchoredPosition.x).Select(t => t.text).ToArray();
        protected static string[] Rangee(Transform rangee) => DefautsDeLEcran.Textes(rangee).OrderBy(t => ((RectTransform)t.transform.parent).anchoredPosition.x).Select(t => t.text).ToArray();
        protected void ClicSurLAlerte(string sorte) { string nom = ecran.Etat.Alertes.Alertes.First(a => a.Sorte == sorte).Nom; ExecuteEvents.Execute(ecran.Alertes.Cadre.Cast<Transform>().First(t => t.gameObject.activeSelf && t.name == nom).gameObject, new PointerEventData(null) { button = PointerEventData.InputButton.Left }, ExecuteEvents.pointerClickHandler); }
        // Une toile nue, pour une pièce seule.
        protected RectTransform Toile() { var o = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas)); aJeter.Add(o); return (RectTransform)o.transform; }
    }
}
