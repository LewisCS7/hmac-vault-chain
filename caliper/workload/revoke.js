'use strict';

// Round « révocation » : RevocationContract:Revoquer (écriture).
// Chaque worker inscrit `preload` utilisateurs à l'initialisation (non mesurée), puis en révoque un par
// transaction. `preload` doit donc être >= txNumber / nombre de workers.
const { WorkloadModuleBase } = require('@hyperledger/caliper-core');
const { makeIdGenerator, registerRequest, revokeRequest } = require('./common');

class RevokeWorkload extends WorkloadModuleBase {
    async initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext) {
        await super.initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext);
        const preload = (roundArguments && roundArguments.preload) || 50;
        const nextId = makeIdGenerator('rev', workerIndex);
        this.users = [];
        for (let i = 0; i < preload; i++) {
            const id = nextId();
            await this.sutAdapter.sendRequests(registerRequest(id));
            this.users.push(id);
        }
        this.cursor = 0;
    }

    async submitTransaction() {
        if (this.cursor >= this.users.length) {
            throw new Error('preload insuffisant : plus aucun utilisateur actif à révoquer');
        }
        await this.sutAdapter.sendRequests(revokeRequest(this.users[this.cursor++]));
    }
}

module.exports.createWorkloadModule = () => new RevokeWorkload();
