'use strict';

// Round « journalisation » : AuditContract:InscrireDecision (écriture, clé unique par transaction).
const { WorkloadModuleBase } = require('@hyperledger/caliper-core');
const { makeIdGenerator, auditRequest } = require('./common');

class AuditWorkload extends WorkloadModuleBase {
    async initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext) {
        await super.initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext);
        this.nextId = makeIdGenerator('aud', workerIndex);
    }

    async submitTransaction() {
        await this.sutAdapter.sendRequests(auditRequest(this.nextId()));
    }
}

module.exports.createWorkloadModule = () => new AuditWorkload();
