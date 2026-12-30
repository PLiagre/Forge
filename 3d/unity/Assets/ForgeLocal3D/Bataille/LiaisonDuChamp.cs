using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;

namespace Forge.Bataille
{
    // Les intentions du champ, écrites comme `sim/intentions.py` les attend. Le monde les applique sur-le-champ, au pas suivant de la bataille.
    public static class IntentionsDuChamp
    {
        static string Tete(string type, string maison, long bataille) => "{\"type\":\"" + type + "\",\"maison\":\"" + (!string.IsNullOrWhiteSpace(maison) ? maison.Replace("\\", "\\\\").Replace("\"", "\\\"") : throw new ArgumentException("maison non confirmée par le monde", nameof(maison))) + "\",\"bataille\":" + bataille.ToString(CultureInfo.InvariantCulture);
        public static string Confier(string maison, long bataille, bool confiee) => Tete("confier_bataille", maison, bataille) + ",\"confiee\":" + (confiee ? "true" : "false") + "}";
        public static string Ordonner(string maison, long bataille, IEnumerable<OrdreDeTroupe> ordres) => Tete("ordonner_aux_troupes", maison, bataille) + ",\"ordres\":[" + string.Join(",", ordres.Select(o => o.EnJson)) + "]}";
    }

    // Ce que le monde a répondu à un geste : les ordres demandés, ceux qu'il a pris, et le premier refus qu'il a donné.
    public sealed class ReponseDuMonde { public string Quoi, Refus; public IReadOnlyList<OrdreDeTroupe> Demandes, Ordres = new OrdreDeTroupe[0]; }

    // Le fil entre le champ et le monde : les gestes partent l'un après l'autre, dans l'ordre où ils sont faits, hors du fil principal.
    public sealed class LiaisonDuChamp : IDisposable
    {
        readonly Func<string, RecuIntention> deposer; readonly Action fermer; readonly Queue<Task<ReponseDuMonde>> partis = new Queue<Task<ReponseDuMonde>>(); Task<ReponseDuMonde> dernier; readonly string maison; readonly long bataille;
        public bool EnVol => partis.Count > 0;

        public LiaisonDuChamp(string maison, long bataille, Func<string, RecuIntention> deposer, Action fermer = null) { this.maison = maison; this.bataille = bataille; this.deposer = deposer; this.fermer = fermer; }
        public static LiaisonDuChamp Locale(int port, string maison, long bataille) { var c = new ClientIntention(port, TimeSpan.FromSeconds(10)); return new LiaisonDuChamp(maison, bataille, c.Deposer, c.Dispose); }
        public void Dispose() => fermer?.Invoke();

        void Partir(Func<ReponseDuMonde> geste) { var avant = dernier; dernier = Task.Run(async () => { if (avant != null) try { await avant; } catch { } return geste(); }); partis.Enqueue(dernier); }

        public void Confier(bool confiee, string quoi) => Partir(() => Deposer(IntentionsDuChamp.Confier(maison, bataille, confiee), quoi, null));

        // Le monde prend tous les ordres d'un envoi ou aucun. Quand il en refuse un, une troupe qui vient de fuir par exemple, les autres repartent un à un : elles n'attendent pas pour lui.
        public void Ordonner(IReadOnlyList<OrdreDeTroupe> ordres, string quoi)
        {
            if (ordres.Count == 0) return; Partir(() =>
            {
                var tout = Deposer(IntentionsDuChamp.Ordonner(maison, bataille, ordres), quoi, ordres); if (tout.Refus == null || ordres.Count == 1) return tout; var un = ordres.Select(o => Deposer(IntentionsDuChamp.Ordonner(maison, bataille, new[] { o }), quoi, new[] { o })).ToList();
                var pris = un.Where(r => r.Refus == null).SelectMany(r => r.Ordres).ToList(); return new ReponseDuMonde { Quoi = quoi, Demandes = ordres, Ordres = pris, Refus = pris.Count > 0 ? null : un.First(r => r.Refus != null).Refus };
            });
        }
        ReponseDuMonde Deposer(string json, string quoi, IReadOnlyList<OrdreDeTroupe> ordres)
        {
            var recu = deposer(json); return recu.Acceptee ? new ReponseDuMonde { Quoi = quoi, Demandes = ordres, Ordres = ordres ?? new OrdreDeTroupe[0] } : new ReponseDuMonde { Quoi = quoi, Demandes = ordres, Refus = recu.Presente ? SansRang(recu.Erreur) : "le monde n'a pas reçu l'ordre" };
        }
        // « ordre 2 : cette troupe est en déroute… » : le rang ne dit rien au joueur.
        static string SansRang(string refus) { int i = refus.StartsWith("ordre ", StringComparison.Ordinal) ? refus.IndexOf(" : ", StringComparison.Ordinal) : -1; return i > 0 && refus.Substring(6, i - 6).All(char.IsDigit) ? refus.Substring(i + 3) : refus; }

        // Les réponses arrivées, dans l'ordre des gestes ; du fil principal.
        public IEnumerable<ReponseDuMonde> Ramasser() { while (partis.Count > 0 && partis.Peek().IsCompleted) { var t = partis.Dequeue(); yield return t.IsFaulted ? new ReponseDuMonde { Refus = t.Exception.GetBaseException().Message } : t.Result; } }
    }
}
