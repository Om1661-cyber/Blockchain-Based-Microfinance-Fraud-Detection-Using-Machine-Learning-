// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/MicrofinanceLoanRegistry.sol";

contract MicrofinanceLoanRegistryTest is Test {
    MicrofinanceLoanRegistry public registry;

    uint256 internal adminPrivateKey = 0xA11CE;
    uint256 internal oraclePrivateKey = 0xB0B;
    uint256 internal borrowerPrivateKey = 0xCAFE;
    uint256 internal reviewerPrivateKey = 0xD00D;
    uint256 internal recorderPrivateKey = 0xEEC;

    address internal admin;
    address internal oracleSigner;
    address internal borrower;
    address internal reviewer;
    address internal recorder;
    address internal stranger = address(0x9999);

    bytes32 internal testIdentityHash = keccak256("TEST_BORROWER_NATIONAL_ID_HMAC");
    bytes32 internal testAppHash = keccak256("CANONICAL_APP_V1");
    bytes32 internal testModelHash = keccak256("MODEL_SHA256_V2");

    function setUp() public {
        admin = vm.addr(adminPrivateKey);
        oracleSigner = vm.addr(oraclePrivateKey);
        borrower = vm.addr(borrowerPrivateKey);
        reviewer = vm.addr(reviewerPrivateKey);
        recorder = vm.addr(recorderPrivateKey);

        vm.startPrank(admin);
        registry = new MicrofinanceLoanRegistry(admin, oracleSigner);
        registry.grantRole(registry.RECORDER_ROLE(), recorder);
        registry.grantRole(registry.REVIEWER_ROLE(), reviewer);
        vm.stopPrank();
    }

    // --- HELPER: EIP-712 SIGNATURE BUILDER ---

    function _getOracleSignature(
        uint256 loanId,
        bytes32 applicationHash,
        MicrofinanceLoanRegistry.RiskLevel riskLevel,
        bytes32 modelHash,
        uint256 nonce,
        uint256 deadline,
        uint256 privateKey
    ) internal view returns (bytes memory) {
        bytes32 structHash = keccak256(
            abi.encode(
                registry.RISK_SCORE_TYPEHASH(),
                loanId,
                applicationHash,
                uint8(riskLevel),
                modelHash,
                nonce,
                deadline
            )
        );

        bytes32 domainSeparator = keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
                keccak256(bytes("MicrofinanceLoanRegistry")),
                keccak256(bytes("2")),
                block.chainid,
                address(registry)
            )
        );

        bytes32 digest = keccak256(abi.encodePacked("\x19\x01", domainSeparator, structHash));
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(privateKey, digest);
        return abi.encodePacked(r, s, v);
    }

    function _getBorrowerConsent(
        uint256 loanId,
        bytes32 applicationHash,
        uint256 privateKey
    ) internal view returns (bytes memory) {
        bytes32 structHash = keccak256(
            abi.encode(
                registry.BORROWER_CONSENT_TYPEHASH(),
                loanId,
                applicationHash
            )
        );

        bytes32 domainSeparator = keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
                keccak256(bytes("MicrofinanceLoanRegistry")),
                keccak256(bytes("2")),
                block.chainid,
                address(registry)
            )
        );

        bytes32 digest = keccak256(abi.encodePacked("\x19\x01", domainSeparator, structHash));
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(privateKey, digest);
        return abi.encodePacked(r, s, v);
    }

    // --- TEST 1: ROLES & INITIALIZATION ---

    function test_InitialRolesAndSetup() public view {
        assertTrue(registry.hasRole(registry.DEFAULT_ADMIN_ROLE(), admin));
        assertTrue(registry.hasRole(registry.ADMIN_ROLE(), admin));
        assertTrue(registry.hasRole(registry.RECORDER_ROLE(), recorder));
        assertTrue(registry.hasRole(registry.REVIEWER_ROLE(), reviewer));
        assertEq(registry.scoringSigner(), oracleSigner);
    }

    // --- TEST 2: TWO-STEP ADMIN TRANSFER ---

    function test_AdminTransferTwoStep() public {
        address newAdmin = address(0x7777);

        // Unauthorized cannot transfer
        vm.prank(stranger);
        vm.expectRevert();
        registry.transferAdmin(newAdmin);

        // Admin initiates
        vm.prank(admin);
        registry.transferAdmin(newAdmin);
        assertEq(registry.pendingAdmin(), newAdmin);

        // Stranger cannot accept
        vm.prank(stranger);
        vm.expectRevert(MicrofinanceLoanRegistry.Unauthorized.selector);
        registry.acceptAdmin();

        // New admin accepts
        vm.prank(newAdmin);
        registry.acceptAdmin();

        assertTrue(registry.hasRole(registry.ADMIN_ROLE(), newAdmin));
        assertEq(registry.pendingAdmin(), address(0));
    }

    // --- TEST 3: PAUSE & UNPAUSE ---

    function test_PauseAndUnpause() public {
        vm.prank(admin);
        registry.pause();
        assertTrue(registry.paused());

        // State change fails while paused
        vm.prank(recorder);
        vm.expectRevert();
        registry.registerLoan(101, testAppHash, 0);

        vm.prank(admin);
        registry.unpause();
        assertFalse(registry.paused());

        vm.prank(recorder);
        registry.registerLoan(101, testAppHash, 0);
        assertTrue(registry.loanExists(101));
    }

    // --- TEST 4: BACKWARDS COMPATIBLE REGISTER ---

    function test_BackwardsCompatibleRegister() public {
        vm.prank(recorder);
        registry.registerLoan(201, testAppHash, 1);

        assertTrue(registry.loanExists(201));
        assertTrue(registry.verifyLoan(201, testAppHash));

        (uint256 id, bytes32 hash, uint8 risk, uint256 time, address actor, bool exists) = registry.getLoan(201);
        assertEq(id, 201);
        assertEq(hash, testAppHash);
        assertEq(risk, 1);
        assertEq(actor, recorder);
        assertTrue(exists);
        assertGt(time, 0);

        // Duplicate loan ID reverts
        vm.prank(recorder);
        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.LoanAlreadyExists.selector, 201));
        registry.registerLoan(201, testAppHash, 0);
    }

    // --- TEST 5: RECORD SCORED LOAN (EIP-712 ORACLE) ---

    function test_RecordScoredLoanValid() public {
        uint256 loanId = 301;
        uint256 deadline = block.timestamp + 1 hours;

        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        bytes memory borrowerSig = _getBorrowerConsent(
            loanId,
            testAppHash,
            borrowerPrivateKey
        );

        vm.prank(recorder);
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            borrowerSig
        );

        assertTrue(registry.loanExists(loanId));
        assertTrue(registry.hasBorrowerConsented(loanId));
        assertTrue(registry.verifyLoan(loanId, testAppHash));
    }

    // --- TEST 6: REPLAY ATTACK ON SIGNATURE ---

    function test_ReplayAttackOnSignature() public {
        uint256 loanId = 401;
        uint256 deadline = block.timestamp + 1 hours;

        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        vm.prank(recorder);
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            ""
        );

        // Replay on same loan ID reverts with LoanAlreadyExists
        vm.prank(recorder);
        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.LoanAlreadyExists.selector, loanId));
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            ""
        );
    }

    // --- TEST 7: EXPIRED ORACLE SIGNATURE ---

    function test_ExpiredOracleSignature() public {
        uint256 loanId = 501;
        uint256 deadline = block.timestamp - 1 seconds;

        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        vm.prank(recorder);
        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.SignatureExpired.selector, deadline, block.timestamp));
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            ""
        );
    }

    // --- TEST 8: INVALID ORACLE SIGNER ---

    function test_InvalidOracleSigner() public {
        uint256 loanId = 601;
        uint256 deadline = block.timestamp + 1 hours;

        // Signed by stranger instead of oracleSigner
        bytes memory badSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            0x9999111
        );

        vm.prank(recorder);
        vm.expectRevert(MicrofinanceLoanRegistry.InvalidOracleSignature.selector);
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            badSig,
            ""
        );
    }

    // --- TEST 9: LIFECYCLE TRANSITIONS VALID ---

    function test_LifecycleTransitionsValid() public {
        uint256 loanId = 701;
        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        bytes32 hash2 = keccak256("REVIEW_STATE");
        bytes32 hash3 = keccak256("APPROVED_STATE");
        bytes32 hash4 = keccak256("DISBURSED_STATE");
        bytes32 hash5 = keccak256("REPAYING_STATE");
        bytes32 hash6 = keccak256("CLOSED_STATE");

        // Submitted -> UnderReview
        vm.prank(reviewer);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.UnderReview, hash2);

        // UnderReview -> Approved
        vm.prank(reviewer);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Approved, hash3);

        // Approved -> Disbursed
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Disbursed, hash4);

        // Disbursed -> Repaying
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Repaying, hash5);

        // Repaying -> Closed
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Closed, hash6);

        MicrofinanceLoanRegistry.LoanSnapshot memory latest = registry.getLatest(loanId);
        assertEq(uint8(latest.status), uint8(MicrofinanceLoanRegistry.LoanStatus.Closed));
        assertEq(latest.applicationHash, hash6);
        assertEq(registry.getLoanSnapshotCount(loanId), 6);
    }

    // --- TEST 10: LIFECYCLE TRANSITIONS INVALID ---

    function test_LifecycleTransitionsInvalid() public {
        uint256 loanId = 801;
        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        // Submitted directly to Closed is illegal
        vm.prank(reviewer);
        vm.expectRevert(
            abi.encodeWithSelector(
                MicrofinanceLoanRegistry.InvalidStatusTransition.selector,
                loanId,
                MicrofinanceLoanRegistry.LoanStatus.Submitted,
                MicrofinanceLoanRegistry.LoanStatus.Closed
            )
        );
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Closed, testAppHash);
    }

    // --- TEST 11: CROSS-INSTITUTION BORROWER REGISTRY ---

    function test_BorrowerRegistryAutomaticTracking() public {
        uint256 loanId = 901;
        uint256 deadline = block.timestamp + 1 hours;

        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        vm.prank(recorder);
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            ""
        );

        // Move to Approved
        vm.prank(reviewer);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Approved, testAppHash);

        MicrofinanceLoanRegistry.BorrowerStats memory stats = registry.checkBorrower(testIdentityHash);
        assertEq(stats.activeLoanCount, 1);
        assertEq(stats.totalLoans, 1);
        assertEq(stats.defaultCount, 0);

        // Disburse, Repay, then Default
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Disbursed, testAppHash);
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Repaying, testAppHash);
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Defaulted, testAppHash);

        stats = registry.checkBorrower(testIdentityHash);
        assertEq(stats.activeLoanCount, 0);
        assertEq(stats.defaultCount, 1);
    }

    // --- TEST 12: MULTI-SIG BLACKLIST FLOW ---

    function test_MultiSigBlacklistFlow() public {
        bytes32 targetIdentity = keccak256("BAD_ACTOR_HMAC");

        // Approval 1: Admin proposes
        vm.prank(admin);
        registry.confirmBlacklist(targetIdentity, true);
        assertFalse(registry.checkBorrower(targetIdentity).isBlacklisted);

        // Same admin cannot approve twice
        vm.prank(admin);
        vm.expectRevert();
        registry.confirmBlacklist(targetIdentity, true);

        // Approval 2: Reviewer confirms -> Executed!
        vm.prank(reviewer);
        registry.confirmBlacklist(targetIdentity, true);
        assertTrue(registry.checkBorrower(targetIdentity).isBlacklisted);

        // New loan from blacklisted borrower is blocked
        uint256 loanId = 1001;
        uint256 deadline = block.timestamp + 1 hours;
        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        vm.prank(recorder);
        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.BorrowerIsBlacklisted.selector, targetIdentity));
        registry.recordScoredLoan(
            loanId,
            targetIdentity,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            ""
        );
    }

    // --- TEST 13: MULTI-SIG SCORING SIGNER UPDATE ---

    function test_MultiSigScoringSignerFlow() public {
        address newSigner = address(0x8888);

        // Approval 1 by Reviewer
        vm.prank(reviewer);
        registry.confirmScoringSigner(newSigner);
        assertEq(registry.scoringSigner(), oracleSigner);

        // Approval 2 by Admin
        vm.prank(admin);
        registry.confirmScoringSigner(newSigner);
        assertEq(registry.scoringSigner(), newSigner);
    }

    // --- TEST 14: FUZZ TEST LOAN STATUS TRANSITIONS ---

    function testFuzz_LoanTransitions(uint8 targetStatus) public {
        targetStatus = uint8(bound(targetStatus, 0, 7));
        uint256 loanId = 2001;

        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        MicrofinanceLoanRegistry.LoanStatus target = MicrofinanceLoanRegistry.LoanStatus(targetStatus);

        vm.prank(reviewer);
        if (
            target == MicrofinanceLoanRegistry.LoanStatus.UnderReview ||
            target == MicrofinanceLoanRegistry.LoanStatus.Approved ||
            target == MicrofinanceLoanRegistry.LoanStatus.Rejected
        ) {
            registry.updateLoanStatus(loanId, target, testAppHash);
            MicrofinanceLoanRegistry.LoanSnapshot memory latest = registry.getLatest(loanId);
            assertEq(uint8(latest.status), targetStatus);
        } else {
            vm.expectRevert();
            registry.updateLoanStatus(loanId, target, testAppHash);
        }
    }

    // --- TEST 15: FUZZ TEST HASH VERIFICATION TAMPER DETECTION ---

    function testFuzz_VerifyLoanTamper(bytes32 alteredHash) public {
        vm.assume(alteredHash != testAppHash);
        uint256 loanId = 3001;

        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        assertTrue(registry.verifyLoan(loanId, testAppHash));
        assertFalse(registry.verifyLoan(loanId, alteredHash));
    }

    // --- ADDITIONAL COVERAGE TESTS ---

    function test_BorrowerConsentInvalidSigner() public {
        uint256 loanId = 4001;
        uint256 deadline = block.timestamp + 1 hours;

        bytes memory oracleSig = _getOracleSignature(
            loanId,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            0,
            deadline,
            oraclePrivateKey
        );

        // Invalid signature bytes
        bytes memory badBorrowerSig = hex"12345678";

        vm.prank(recorder);
        vm.expectRevert();
        registry.recordScoredLoan(
            loanId,
            testIdentityHash,
            testAppHash,
            MicrofinanceLoanRegistry.RiskLevel.LOW,
            testModelHash,
            deadline,
            oracleSig,
            badBorrowerSig
        );
    }

    function test_GetLoanHistoryNotFoundRevert() public {
        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.LoanNotFound.selector, 99999));
        registry.getLoanHistory(99999);

        vm.expectRevert(abi.encodeWithSelector(MicrofinanceLoanRegistry.LoanNotFound.selector, 99999));
        registry.getLatest(99999);

        (uint256 id,,,, address actor, bool exists) = registry.getLoan(99999);
        assertEq(id, 99999);
        assertEq(actor, address(0));
        assertFalse(exists);
        assertEq(registry.getLoanSnapshotCount(99999), 0);
    }

    function test_EmptyApplicationHashReverts() public {
        vm.prank(recorder);
        vm.expectRevert(MicrofinanceLoanRegistry.EmptyHash.selector);
        registry.registerLoan(5001, bytes32(0), 0);
    }

    function test_InvalidRiskLevelRevert() public {
        vm.prank(recorder);
        vm.expectRevert(MicrofinanceLoanRegistry.InvalidRiskLevel.selector);
        registry.registerLoan(6001, testAppHash, 5);
    }

    function test_MultiSigUnauthorizedAndZeroAddressReverts() public {
        vm.prank(stranger);
        vm.expectRevert(MicrofinanceLoanRegistry.Unauthorized.selector);
        registry.confirmBlacklist(testIdentityHash, true);

        vm.prank(stranger);
        vm.expectRevert(MicrofinanceLoanRegistry.Unauthorized.selector);
        registry.confirmScoringSigner(address(0x123));

        vm.prank(admin);
        vm.expectRevert(MicrofinanceLoanRegistry.ZeroAddress.selector);
        registry.confirmScoringSigner(address(0));
    }

    function test_TerminalStateTransitionsRevert() public {
        uint256 loanId = 7001;
        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        // Move to Rejected
        vm.prank(reviewer);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Rejected, testAppHash);

        // Cannot move out of Rejected
        vm.prank(reviewer);
        vm.expectRevert();
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Approved, testAppHash);
    }

    function test_DefaultedToClosedTransition() public {
        uint256 loanId = 8001;
        vm.prank(recorder);
        registry.registerLoan(loanId, testAppHash, 0);

        vm.prank(reviewer);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Approved, testAppHash);
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Disbursed, testAppHash);
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Repaying, testAppHash);
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Defaulted, testAppHash);

        // Defaulted -> Closed (write-off / settled)
        vm.prank(recorder);
        registry.updateLoanStatus(loanId, MicrofinanceLoanRegistry.LoanStatus.Closed, testAppHash);

        MicrofinanceLoanRegistry.LoanSnapshot memory latest = registry.getLatest(loanId);
        assertEq(uint8(latest.status), uint8(MicrofinanceLoanRegistry.LoanStatus.Closed));
    }
}
