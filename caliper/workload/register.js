'use strict';

// Round « inscription » : RegistreContract:EnregistrerGabarit (écriture, endossement des 2 organisations).
const { WorkloadModuleBase } = require('@hyperledger/caliper-core');
const { makeIdGenerator, registerRequest } = require('./common');

class RegisterWorkload extends WorkloadModuleBase {
    async initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext) {
        await super.initializeWorkloadModule(workerIndex, totalWorkers, roundIndex, roundArguments, sutAdapter, sutContext);
        this.nextId = makeIdGenerator('reg', workerIndex);
    }

    async submitTransaction() {
        await this.sutAdapter.sendRequests(registerRequest(this.nextId()));
    }
}

module.exports.createWorkloadModule = () => new RegisterWorkload();
