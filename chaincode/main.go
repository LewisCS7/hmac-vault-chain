// Chaincode Hyperledger Fabric : registre des gabarits, révocation et journal d'audit.
//
// Aucune donnée biométrique n'est écrite sur la chaîne : seulement H(V), le CID du coffre
// chiffré stocké hors chaîne et H(s). La règle d'approbation exigeant un pair de chaque
// organisation est fixée au déploiement (voir README).
package main

import (
	"encoding/json"
	"fmt"

	"github.com/hyperledger/fabric-contract-api-go/v2/contractapi"
)

// Template est l'enregistrement d'un gabarit dans le registre.
type Template struct {
	UserID  string `json:"userId"`
	HVault  string `json:"hVault"`
	CID     string `json:"cid"`
	HSecret string `json:"hSecret"`
	Version int    `json:"version"`
	Revoked bool   `json:"revoked"`
}

// Revocation garde la trace de chaque révocation.
type Revocation struct {
	UserID  string `json:"userId"`
	Version int    `json:"version"`
	Reason  string `json:"reason"`
	TxTime  int64  `json:"txTime"`
}

func tplKey(userID string) string { return "TPL_" + userID }

func readTemplate(ctx contractapi.TransactionContextInterface, userID string) (*Template, error) {
	b, err := ctx.GetStub().GetState(tplKey(userID))
	if err != nil {
		return nil, err
	}
	if b == nil {
		return nil, nil
	}
	var t Template
	if err := json.Unmarshal(b, &t); err != nil {
		return nil, err
	}
	return &t, nil
}

func writeTemplate(ctx contractapi.TransactionContextInterface, t *Template) error {
	b, err := json.Marshal(t)
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(tplKey(t.UserID), b)
}

// ---------------------------------------------------------------------------
// Registre des gabarits

type RegistreContract struct{ contractapi.Contract }

// EnregistrerGabarit inscrit H(V), le CID et H(s). Refusé si un gabarit actif existe déjà.
func (c *RegistreContract) EnregistrerGabarit(ctx contractapi.TransactionContextInterface,
	userID, hVault, cid, hSecret string) (*Template, error) {
	if len(hVault) != 64 || len(hSecret) != 64 {
		return nil, fmt.Errorf("H(V) et H(s) doivent être des empreintes SHA-256 en hexadécimal")
	}
	cur, err := readTemplate(ctx, userID)
	if err != nil {
		return nil, err
	}
	version := 1
	if cur != nil {
		if !cur.Revoked {
			return nil, fmt.Errorf("un gabarit actif existe déjà pour %s : révoquez-le d'abord", userID)
		}
		version = cur.Version + 1
	}
	t := &Template{UserID: userID, HVault: hVault, CID: cid, HSecret: hSecret, Version: version}
	if err := writeTemplate(ctx, t); err != nil {
		return nil, err
	}
	return t, ctx.GetStub().SetEvent("GabaritEnregistre", []byte(userID))
}

// LireGabarit renvoie l'enregistrement courant (ou rien).
func (c *RegistreContract) LireGabarit(ctx contractapi.TransactionContextInterface,
	userID string) (*Template, error) {
	return readTemplate(ctx, userID)
}

// ---------------------------------------------------------------------------
// Révocation

type RevocationContract struct{ contractapi.Contract }

// Revoquer désactive la version courante du gabarit et garde la trace de la révocation.
func (c *RevocationContract) Revoquer(ctx contractapi.TransactionContextInterface,
	userID, reason string) error {
	t, err := readTemplate(ctx, userID)
	if err != nil {
		return err
	}
	if t == nil || t.Revoked {
		return fmt.Errorf("aucun gabarit actif à révoquer pour %s", userID)
	}
	ts, err := ctx.GetStub().GetTxTimestamp()
	if err != nil {
		return err
	}
	t.Revoked = true
	if err := writeTemplate(ctx, t); err != nil {
		return err
	}
	r := Revocation{UserID: userID, Version: t.Version, Reason: reason, TxTime: ts.Seconds}
	b, _ := json.Marshal(r)
	key, err := ctx.GetStub().CreateCompositeKey("REV", []string{userID, fmt.Sprintf("%06d", t.Version)})
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(key, b)
}

// StatutGabarit indique si le gabarit courant est actif et sa version.
func (c *RevocationContract) StatutGabarit(ctx contractapi.TransactionContextInterface,
	userID string) (string, error) {
	t, err := readTemplate(ctx, userID)
	if err != nil {
		return "", err
	}
	if t == nil {
		return "absent", nil
	}
	if t.Revoked {
		return fmt.Sprintf("revoque (version %d)", t.Version), nil
	}
	return fmt.Sprintf("actif (version %d)", t.Version), nil
}

// ---------------------------------------------------------------------------
// Journal d'audit

type AuditContract struct{ contractapi.Contract }

type decision struct {
	UserID    string  `json:"user_id"`
	Accepted  bool    `json:"accepted"`
	Reason    string  `json:"reason"`
	Version   int     `json:"version"`
	Verifier  string  `json:"verifier"`
	TS        float64 `json:"ts"`
	Signature string  `json:"signature"`
}

// InscrireDecision ajoute une décision signée. Les entrées ne sont jamais modifiées ni effacées.
func (c *AuditContract) InscrireDecision(ctx contractapi.TransactionContextInterface,
	entryJSON string) error {
	var d decision
	if err := json.Unmarshal([]byte(entryJSON), &d); err != nil {
		return fmt.Errorf("décision illisible : %v", err)
	}
	if d.UserID == "" || d.Signature == "" {
		return fmt.Errorf("décision incomplète : identifiant et signature obligatoires")
	}
	key, err := ctx.GetStub().CreateCompositeKey("AUD", []string{d.UserID, ctx.GetStub().GetTxID()})
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(key, []byte(entryJSON))
}

// LireHistorique renvoie toutes les décisions concernant un utilisateur.
func (c *AuditContract) LireHistorique(ctx contractapi.TransactionContextInterface,
	userID string) ([]string, error) {
	it, err := ctx.GetStub().GetStateByPartialCompositeKey("AUD", []string{userID})
	if err != nil {
		return nil, err
	}
	defer it.Close()
	var out []string
	for it.HasNext() {
		kv, err := it.Next()
		if err != nil {
			return nil, err
		}
		out = append(out, string(kv.Value))
	}
	return out, nil
}

func main() {
	reg := &RegistreContract{}
	reg.Name = "RegistreContract"
	rev := &RevocationContract{}
	rev.Name = "RevocationContract"
	aud := &AuditContract{}
	aud.Name = "AuditContract"
	cc, err := contractapi.NewChaincode(reg, rev, aud)
	if err != nil {
		panic(err)
	}
	if err := cc.Start(); err != nil {
		panic(err)
	}
}
