using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Le lieu d'une bataille en quelques traits, pris au champ que le monde sert : ce que la fenêtre en dit avant le combat.
    public sealed class LieuDeBataille
    {
        public const string NEIGE = "neige", BOUE = "boue";
        public string Saison, Sol, Relief; public float LargeurDeLEau; public int Bois, Hauteurs;
        public static LieuDeBataille De(ChampDeCombat c) => new LieuDeBataille { Saison = c.Saison, Sol = c.Sol, Relief = c.Relief, LargeurDeLEau = c.Eau == null ? 0 : c.LargeurDeLEau, Bois = c.Bois.Length, Hauteurs = c.Collines.Length };
    }

    // Ce que les écrans demandent au monde pour une bataille ou des murs, en plus de ce qu'ils lisent chaque seconde. Chaque appel attend sa réponse : il se fait hors du
    // fil principal, sauf `Entrer`, qui ouvre le champ.
    public sealed class ServiceDeBataille
    {
        // Le lieu d'une bataille ; le nom d'une maison et de son chef ; la bataille confiée, livrée jusqu'au bout ; un ordre ; ce que coûterait de relever les murs
        // d'une terre pour une maison ; l'entrée sur le champ, fausse quand une autre vue s'ouvre déjà.
        public Func<long, Lecture<LieuDeBataille>> Lieu; public Func<string, Lecture<MaisonLue>> Maison; public Func<long, Lecture<BatailleLue>> Achever; public Func<string, RecuIntention> Deposer; public Func<long, string, Lecture<DevisDeChantier>> Reparation; public Func<long, bool> Entrer;

        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10), LONG = TimeSpan.FromSeconds(60);
        // Les pas demandés d'un coup : une bataille n'en compte pas plus. Les appels au plus, pour qu'un monde qui ne la finirait pas ne tienne pas l'écran.
        const int PAS = 1080, APPELS = 4;

        public static ServiceDeBataille Local(int port) => new ServiceDeBataille
        {
            Lieu = id => { using var c = new ClientBataille(port, DELAI); return Extraire(c.Lire(id, PAS), b => LieuDeBataille.De(b.Champ)); },
            Maison = id => { using var c = new ClientMaison(port, DELAI); return c.Lire(id); },
            Achever = id => { using var c = new ClientBataille(port, LONG); var lue = c.Avancer(id, PAS); for (int i = 1; i < APPELS && lue.Presente && lue.Donnees.Etat == BatailleLue.EN_COURS; i++) lue = c.Avancer(id, PAS); return lue; },
            Deposer = json => { using var c = new ClientIntention(port, DELAI); return c.Deposer(json); },
            Reparation = (cellule, maison) => { using var c = new ClientCite(port, DELAI); return c.Deviser(cellule, maison, ClientCite.REPARATION); },
            Entrer = id => PassageALaBataille.Entrer(id, port),
        };
        static Lecture<T> Extraire<S, T>(Lecture<S> lue, Func<S, T> prendre) where S : class where T : class => lue.Presente ? Lecture<T>.De(prendre(lue.Donnees)) : Lecture<T>.Absent(lue.Absence);
    }

    // Des lectures qu'un écran demande en s'écrivant, et qui se gardent : une à la fois, hors du fil principal. Ce qu'on savait d'un autre jour se lit tant que le neuf n'est
    // pas revenu. Une lecture manquée se redemande plus tard, si un écran la veut encore.
    public sealed class LecturesGardees<TCle, T> where T : class
    {
        public const double REPRISE_S = 2;
        readonly Func<TCle, Lecture<T>> lire; readonly Dictionary<TCle, (T donnee, long jour)> lues = new Dictionary<TCle, (T, long)>(); readonly List<(TCle cle, long jour)> voulues = new List<(TCle, long)>(); Task<Lecture<T>> vol; (TCle cle, long jour) partie; double reprise;
        public LecturesGardees(Func<TCle, Lecture<T>> lire) { this.lire = lire; }
        // Change à chaque lecture revenue.
        public int Version { get; private set; } public bool EnVol => vol != null;

        public T De(TCle cle, long jour = 0)
        {
            bool sue = lues.TryGetValue(cle, out var l); if (sue && l.jour == jour) return l.donnee; if (!voulues.Contains((cle, jour)) && !(vol != null && partie.Equals((cle, jour)))) voulues.Add((cle, jour)); return sue ? l.donnee : null;
        }
        // À chaque image, du fil principal.
        public void Pas(double maintenant)
        {
            if (vol != null) { if (!vol.IsCompleted) return; var fini = vol; vol = null; if (!fini.IsFaulted && fini.Result.Presente) { lues[partie.cle] = (fini.Result.Donnees, partie.jour); Version++; } else reprise = maintenant + REPRISE_S; }
            if (lire == null) { voulues.Clear(); return; } if (voulues.Count == 0 || maintenant < reprise) return; partie = voulues[0]; voulues.RemoveAt(0); var cle = partie.cle; vol = Task.Run(() => lire(cle));
        }
    }

    // Qui livre les batailles du joueur : lui, et le monde s'arrête devant chacune ; ou son capitaine, et le monde passe. Le choix se garde d'une partie à l'autre et se dit au monde
    // dès qu'il a confirmé la maison ; il se redit quand il change, et quand le monde revient en arrière. Il part à côté des ordres du joueur, qu'il ne retarde pas.
    public sealed class CommandementDesBatailles
    {
        public const double REPRISE_S = 2; const string CLE = "forge.batailles.mener";
        public static bool Mener { get => PlayerPrefs.GetInt(CLE, 1) != 0; set => PlayerPrefs.SetInt(CLE, value ? 1 : 0); }

        readonly Func<string, RecuIntention> deposer; Task<RecuIntention> vol; (string maison, bool mener)? dite, partie; long dernier; double reprise;
        public CommandementDesBatailles(Func<string, RecuIntention> deposer) { this.deposer = deposer; }
        public bool EnVol => vol != null;

        // À chaque image, du fil principal.
        public void Pas(string maison, long tick, double maintenant)
        {
            if (vol != null) { if (!vol.IsCompleted) return; var fini = vol; vol = null; if (!fini.IsFaulted && fini.Result.Acceptee) dite = partie; else reprise = maintenant + REPRISE_S; }
            if (tick < dernier) dite = null; dernier = tick; (string maison, bool mener) voulue = (maison, Mener); if (maison == null || deposer == null || dite.Equals(voulue) || maintenant < reprise) return;
            partie = voulue; string json = IntentionsDeBataille.Commander(voulue.maison, voulue.mener); vol = Task.Run(() => deposer(json));
        }
    }
}
