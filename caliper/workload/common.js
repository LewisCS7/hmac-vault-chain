'use strict';

const crypto = require('crypto');

const CONTRACT_ID = 'hvc';

/** Empreinte SHA-256 factice (64 caractères hexadécimaux), comme H(V) ou H(s). */
function hex64() {
    return crypto.randomBytes(32).toString('hex');
}

/**
 * Générateur d'identifiants utilisateur uniques.
 * EnregistrerGabarit refuse un utilisateur déjà actif, donc chaque transaction
 * doit viser un identifiant neuf. Le tag temporel évite les collisions entre exécutions.
 */
function makeIdGenerator(prefix, workerIndex) {
    const tag = Date.now().toString(36);
    let n = 0;
    return () => `${prefix}_${tag}_w${workerIndex}_${n++}`;
}

function registerRequest(userId) {
    return {
        contractId: CONTRACT_ID,
        contractFunction: 'RegistreContract:EnregistrerGabarit',
        contractArguments: [userId, hex64(), 'cid-' + userId, hex64()],
        readOnly: false
    };
}

function readRequest(userId) {
    return {
        contractId: CONTRACT_ID,
        contractFunction: 'RegistreContract:LireGabarit',
        contractArguments: [userId],
        readOnly: true
    };
}

function revokeRequest(userId) {
    return {
        contractId: CONTRACT_ID,
        contractFunction: 'RevocationContract:Revoquer',
        contractArguments: [userId, 'banc-essai'],
        readOnly: false
    };
}

/** Décision signée factice : le chaincode exige seulement user_id et signature non vides. */
function auditRequest(userId) {
    const entry = {
        user_id: userId,
        accepted: true,
        reason: 'ok',
        version: 1,
        verifier: 'verifier-1',
        ts: Date.now() / 1000,
        signature: crypto.randomBytes(64).toString('hex')
    };
    return {
        contractId: CONTRACT_ID,
        contractFunction: 'AuditContract:InscrireDecision',
        contractArguments: [JSON.stringify(entry)],
        readOnly: false
    };
}

module.exports = { makeIdGenerator, registerRequest, readRequest, revokeRequest, auditRequest };
