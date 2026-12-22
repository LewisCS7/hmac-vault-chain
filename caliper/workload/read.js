'use strict';

// Round « lecture » : RegistreContract:LireGabarit (lecture seule, un seul pair, sans ordonnancement).
// L'initialisation (non mesurée) inscrit d'abord `preload` utilisateurs par worker.
const { WorkloadModuleBase } = require('@hyperledger/caliper-core');
const { makeIdGenerator, registerRequest, readRequest } = require('./common');

class ReadWorkload extends WorkloadModuleBase {
    async initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext) {
        await super.initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext);
        const preload = (roundArguments && roundArguments.preload) || 50;
        const nextId = makeIdGenerator('read', workerIndex);
        this.users = [];
        for (let i = 0; i < preload; i++) {
            const id = nextId();
            await this.sutAdapter.sendRequests(registerRequest(id));
            this.users.push(id);
        }
    }

    async submitTransaction() {
        const id = this.users[Math.floor(Math.random() * this.users.length)];
        await this.sutAdapter.sendRequests(readRequest(id));
    }
}

module.exports.createWorkloadModule = () => new ReadWorkload();
