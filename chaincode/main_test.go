package main

import (
	"sort"
	"strings"
	"testing"

	"github.com/hyperledger/fabric-chaincode-go/v2/shim"
	"github.com/hyperledger/fabric-contract-api-go/v2/contractapi"
	"github.com/hyperledger/fabric-protos-go-apiv2/ledger/queryresult"
	"google.golang.org/protobuf/types/known/timestamppb"
)

type mockStub struct {
	shim.ChaincodeStubInterface
	state map[string][]byte
	txid  string
	event string
}

func newStub() *mockStub { return &mockStub{state: map[string][]byte{}, txid: "tx0"} }

func (m *mockStub) GetState(k string) ([]byte, error) { return m.state[k], nil }
func (m *mockStub) PutState(k string, v []byte) error { m.state[k] = v; return nil }
func (m *mockStub) GetTxID() string                   { return m.txid }
func (m *mockStub) SetEvent(n string, p []byte) error { m.event = n; return nil }
func (m *mockStub) GetTxTimestamp() (*timestamppb.Timestamp, error) {
	return timestamppb.Now(), nil
}
func (m *mockStub) CreateCompositeKey(t string, attrs []string) (string, error) {
	return "\x00" + t + "\x00" + strings.Join(attrs, "\x00") + "\x00", nil
}

type iter struct {
	kvs []*queryresult.KV
	i   int
}

func (it *iter) HasNext() bool { return it.i < len(it.kvs) }
func (it *iter) Close() error  { return nil }
func (it *iter) Next() (*queryresult.KV, error) {
	kv := it.kvs[it.i]
	it.i++
	return kv, nil
}

func (m *mockStub) GetStateByPartialCompositeKey(t string, attrs []string) (shim.StateQueryIteratorInterface, error) {
	prefix, _ := m.CreateCompositeKey(t, attrs)
	var keys []string
	for k := range m.state {
		if strings.HasPrefix(k, prefix) {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)
	it := &iter{}
	for _, k := range keys {
		it.kvs = append(it.kvs, &queryresult.KV{Key: k, Value: m.state[k]})
	}
	return it, nil
}

func ctxWith(s *mockStub) contractapi.TransactionContextInterface {
	c := new(contractapi.TransactionContext)
	c.SetStub(s)
	return c
}

var h64 = strings.Repeat("a", 64)

// Vérifie que contractapi accepte les trois contrats (signatures, types de retour).
func TestNewChaincode(t *testing.T) {
	reg, rev, aud := &RegistreContract{}, &RevocationContract{}, &AuditContract{}
	reg.Name, rev.Name, aud.Name = "RegistreContract", "RevocationContract", "AuditContract"
	cc, err := contractapi.NewChaincode(reg, rev, aud)
	if err != nil {
		t.Fatalf("NewChaincode: %v", err)
	}
	_ = cc
}

func TestRegistreRevocation(t *testing.T) {
	s := newStub()
	ctx := ctxWith(s)
	reg, rev := &RegistreContract{}, &RevocationContract{}

	if _, err := reg.EnregistrerGabarit(ctx, "u1", "court", "cid", h64); err == nil {
		t.Fatal("un H(V) trop court aurait dû être refusé")
	}
	tp, err := reg.EnregistrerGabarit(ctx, "u1", h64, "cid1", h64)
	if err != nil || tp.Version != 1 || tp.Revoked {
		t.Fatalf("enregistrement: %v %+v", err, tp)
	}
	if s.event != "GabaritEnregistre" {
		t.Fatalf("événement attendu, obtenu %q", s.event)
	}
	if _, err := reg.EnregistrerGabarit(ctx, "u1", h64, "cid2", h64); err == nil {
		t.Fatal("doublon actif aurait dû être refusé")
	}
	got, err := reg.LireGabarit(ctx, "u1")
	if err != nil || got == nil || got.CID != "cid1" {
		t.Fatalf("lecture: %v %+v", err, got)
	}
	if none, err := reg.LireGabarit(ctx, "absent"); err != nil || none != nil {
		t.Fatalf("lecture d'un absent: %v %+v", err, none)
	}
	if st, _ := rev.StatutGabarit(ctx, "u1"); st != "actif (version 1)" {
		t.Fatalf("statut: %q", st)
	}
	if err := rev.Revoquer(ctx, "u1", "perte"); err != nil {
		t.Fatalf("révocation: %v", err)
	}
	if err := rev.Revoquer(ctx, "u1", "perte"); err == nil {
		t.Fatal("double révocation aurait dû être refusée")
	}
	if st, _ := rev.StatutGabarit(ctx, "u1"); st != "revoque (version 1)" {
		t.Fatalf("statut après révocation: %q", st)
	}
	tp, err = reg.EnregistrerGabarit(ctx, "u1", h64, "cid3", h64)
	if err != nil || tp.Version != 2 {
		t.Fatalf("ré-enregistrement: %v %+v", err, tp)
	}
	if st, _ := rev.StatutGabarit(ctx, "inconnu"); st != "absent" {
		t.Fatalf("statut absent: %q", st)
	}
}

func TestAudit(t *testing.T) {
	s := newStub()
	ctx := ctxWith(s)
	aud := &AuditContract{}
	if err := aud.InscrireDecision(ctx, "pas du json"); err == nil {
		t.Fatal("JSON invalide aurait dû être refusé")
	}
	if err := aud.InscrireDecision(ctx, `{"user_id":"u1","accepted":true}`); err == nil {
		t.Fatal("signature manquante aurait dû être refusée")
	}
	e := `{"user_id":"u1","accepted":true,"reason":"ok","version":1,"verifier":"v","ts":1.5,"signature":"sig"}`
	s.txid = "txA"
	if err := aud.InscrireDecision(ctx, e); err != nil {
		t.Fatal(err)
	}
	s.txid = "txB"
	if err := aud.InscrireDecision(ctx, e); err != nil {
		t.Fatal(err)
	}
	h, err := aud.LireHistorique(ctx, "u1")
	if err != nil || len(h) != 2 {
		t.Fatalf("historique: %v %v", err, h)
	}
	if h2, _ := aud.LireHistorique(ctx, "autre"); len(h2) != 0 {
		t.Fatalf("historique d'un autre utilisateur: %v", h2)
	}
}
