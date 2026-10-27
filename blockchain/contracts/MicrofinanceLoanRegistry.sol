// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/AccessControl.sol";
import "@openzeppelin/contracts/utils/Pausable.sol";
import "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";

/**
 * @title MicrofinanceLoanRegistry (v2)
 * @notice Production-grade, immutable decentralized audit ledger for microfinance loan lifecycle tracking.
 * @dev Enforces role-based access control, loan state transitions, append-only state snapshots,
 *      cross-institution borrower metrics, EIP-712 oracle signed risk scores, borrower consent,
 *      and multi-sig approvals for sensitive administration.
 *
 * PRIVACY SPECIFICATION:
 * No plaintext Personally Identifiable Information (PII) is stored on-chain.
 * Identities are represented exclusively by deterministic server-salted HMAC-SHA256 digests (`identityHash`).
 */
contract MicrofinanceLoanRegistry is AccessControl, Pausable, EIP712 {
    using ECDSA for bytes32;

    // --- ROLES ---
    bytes32 public constant ADMIN_ROLE = keccak256("ADMIN_ROLE");
    bytes32 public constant RECORDER_ROLE = keccak256("RECORDER_ROLE");
    bytes32 public constant REVIEWER_ROLE = keccak256("REVIEWER_ROLE");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR_ROLE");

    // --- TWO-STEP ADMIN TRANSFER ---
    address public owner;
    address public pendingAdmin;

    // --- ENUMS ---
    enum LoanStatus {
        Submitted,      // 0
        UnderReview,    // 1
        Approved,       // 2
        Rejected,       // 3
        Disbursed,      // 4
        Repaying,       // 5
        Defaulted,      // 6
        Closed          // 7
    }

    enum RiskLevel {
        LOW,            // 0
        MEDIUM,         // 1
        HIGH            // 2
    }

    // --- STRUCTS ---
    struct LoanSnapshot {
        LoanStatus status;
        bytes32 applicationHash;
        RiskLevel riskLevel;
        bytes32 modelHash;
        uint256 timestamp;
        address actor;
    }

    struct BorrowerStats {
        uint32 activeLoanCount;
        uint32 totalLoans;
        uint32 defaultCount;
        bool isBlacklisted;
    }

    struct LoanMetadata {
        bytes32 identityHash;
        bool borrowerConsented;
        bool exists;
    }

    // --- EIP-712 TYPEHASHES ---
    bytes32 public constant RISK_SCORE_TYPEHASH = keccak256(
        "RiskScore(uint256 loanId,bytes32 applicationHash,uint8 riskLevel,bytes32 modelHash,uint256 nonce,uint256 deadline)"
    );

    bytes32 public constant BORROWER_CONSENT_TYPEHASH = keccak256(
        "BorrowerConsent(uint256 loanId,bytes32 applicationHash)"
    );

    // --- STATE VARIABLES ---
    address public scoringSigner;
    mapping(uint256 => uint256) public loanNonces;

    // Core Loan Storage
    mapping(uint256 => LoanSnapshot[]) private _loanHistory;
    mapping(uint256 => LoanMetadata) public loanMetadata;

    // Cross-institution borrower registry: identityHash (HMAC) => stats
    mapping(bytes32 => BorrowerStats) public borrowerRegistry;

    // Multi-Sig State (2 distinct approvals required)
    uint256 public constant MULTISIG_THRESHOLD = 2;
    mapping(bytes32 => uint256) public multiSigApprovalCounts;
    mapping(bytes32 => mapping(address => bool)) public multiSigApprovals;
    mapping(bytes32 => bool) public multiSigExecuted;

    // --- CUSTOM ERRORS ---
    error Unauthorized();
    error ZeroAddress();
    error EmptyHash();
    error LoanAlreadyExists(uint256 loanId);
    error LoanNotFound(uint256 loanId);
    error InvalidStatusTransition(uint256 loanId, LoanStatus currentStatus, LoanStatus targetStatus);
    error BorrowerIsBlacklisted(bytes32 identityHash);
    error SignatureExpired(uint256 deadline, uint256 currentTimestamp);
    error InvalidOracleSignature();
    error InvalidBorrowerSignature();
    error MultiSigAlreadyApproved(bytes32 proposalHash, address approver);
    error MultiSigAlreadyExecuted(bytes32 proposalHash);
    error MultiSigThresholdNotMet(uint256 approvals, uint256 thresholdRequired);
    error InvalidRiskLevel();

    // --- EVENTS ---
    event LoanRegistered(
        uint256 indexed loanId,
        bytes32 applicationHash,
        uint8 riskLevel,
        uint256 timestamp,
        address recordedBy
    );

    event LoanStatusChanged(
        uint256 indexed loanId,
        LoanStatus indexed from,
        LoanStatus indexed to,
        bytes32 newHash,
        address actor,
        uint256 timestamp
    );

    event BorrowerStatsUpdated(
        bytes32 indexed identityHash,
        uint32 activeLoanCount,
        uint32 totalLoans,
        uint32 defaultCount,
        bool isBlacklisted
    );

    event ScoringSignerUpdated(address indexed oldSigner, address indexed newSigner);
    event ScoringSignerProposed(address indexed proposedSigner);
    event BorrowerBlacklistProposed(bytes32 indexed identityHash, bool isBlacklisted);
    event BorrowerBlacklistUpdated(bytes32 indexed identityHash, bool isBlacklisted);
    event AdminTransferStarted(address indexed currentAdmin, address indexed pendingAdmin);
    event AdminTransferCompleted(address indexed newAdmin);
    event BorrowerConsentRecorded(uint256 indexed loanId, address indexed borrowerAddress);

    constructor(address initialAdmin, address initialScoringSigner)
        EIP712("MicrofinanceLoanRegistry", "2")
    {
        if (initialAdmin == address(0)) revert ZeroAddress();
        if (initialScoringSigner == address(0)) revert ZeroAddress();

        _grantRole(DEFAULT_ADMIN_ROLE, initialAdmin);
        _grantRole(ADMIN_ROLE, initialAdmin);
        _grantRole(RECORDER_ROLE, initialAdmin);
        _grantRole(REVIEWER_ROLE, initialAdmin);
        _grantRole(AUDITOR_ROLE, initialAdmin);

        owner = initialAdmin;
        scoringSigner = initialScoringSigner;
        emit ScoringSignerUpdated(address(0), initialScoringSigner);
    }

    // --- TWO-STEP ADMIN TRANSFER ---

    function transferAdmin(address newAdmin) external onlyRole(ADMIN_ROLE) {
        if (newAdmin == address(0)) revert ZeroAddress();
        pendingAdmin = newAdmin;
        emit AdminTransferStarted(msg.sender, newAdmin);
    }

    function acceptAdmin() external {
        if (msg.sender != pendingAdmin) revert Unauthorized();
        address newAdmin = msg.sender;
        pendingAdmin = address(0);
        owner = newAdmin;

        _grantRole(DEFAULT_ADMIN_ROLE, newAdmin);
        _grantRole(ADMIN_ROLE, newAdmin);
        emit AdminTransferCompleted(newAdmin);
    }

    // --- PAUSABLE CONTROLS ---

    function pause() external onlyRole(ADMIN_ROLE) {
        _pause();
    }

    function unpause() external onlyRole(ADMIN_ROLE) {
        _unpause();
    }

    // --- BACKWARDS COMPATIBILITY WRAPPER ---

    /**
     * @notice Registers initial loan application with backwards-compatible signature for v1 test suites.
     */
    function registerLoan(
        uint256 loanId,
        bytes32 applicationHash,
        uint8 riskLevel
    ) external whenNotPaused onlyRole(RECORDER_ROLE) {
        if (loanMetadata[loanId].exists) revert LoanAlreadyExists(loanId);
        if (applicationHash == bytes32(0)) revert EmptyHash();
        if (riskLevel > uint8(RiskLevel.HIGH)) revert InvalidRiskLevel();

        LoanSnapshot memory snapshot = LoanSnapshot({
            status: LoanStatus.Submitted,
            applicationHash: applicationHash,
            riskLevel: RiskLevel(riskLevel),
            modelHash: bytes32(0),
            timestamp: block.timestamp,
            actor: msg.sender
        });

        _loanHistory[loanId].push(snapshot);
        loanMetadata[loanId] = LoanMetadata({
            identityHash: bytes32(0),
            borrowerConsented: false,
            exists: true
        });

        emit LoanRegistered(loanId, applicationHash, riskLevel, block.timestamp, msg.sender);
        emit LoanStatusChanged(loanId, LoanStatus.Submitted, LoanStatus.Submitted, applicationHash, msg.sender, block.timestamp);
    }

    // --- V2 RECORD SCORED LOAN (EIP-712 ORACLE PATTERN) ---

    function _verifyOracleScore(
        uint256 loanId,
        bytes32 applicationHash,
        RiskLevel riskLevel,
        bytes32 modelHash,
        uint256 deadline,
        bytes calldata oracleSignature
    ) internal {
        if (block.timestamp > deadline) revert SignatureExpired(deadline, block.timestamp);
        uint256 currentNonce = loanNonces[loanId];
        bytes32 structHash = keccak256(
            abi.encode(
                RISK_SCORE_TYPEHASH,
                loanId,
                applicationHash,
                uint8(riskLevel),
                modelHash,
                currentNonce,
                deadline
            )
        );
        bytes32 digest = _hashTypedDataV4(structHash);
        address recoveredSigner = digest.recover(oracleSignature);
        if (recoveredSigner != scoringSigner || scoringSigner == address(0)) {
            revert InvalidOracleSignature();
        }
        loanNonces[loanId] = currentNonce + 1;
    }

    function _verifyBorrowerConsent(
        uint256 loanId,
        bytes32 applicationHash,
        bytes calldata borrowerSignature
    ) internal returns (bool) {
        if (borrowerSignature.length == 0) return false;
        bytes32 consentHash = keccak256(
            abi.encode(
                BORROWER_CONSENT_TYPEHASH,
                loanId,
                applicationHash
            )
        );
        bytes32 consentDigest = _hashTypedDataV4(consentHash);
        address borrowerSigner = consentDigest.recover(borrowerSignature);
        if (borrowerSigner == address(0)) revert InvalidBorrowerSignature();
        emit BorrowerConsentRecorded(loanId, borrowerSigner);
        return true;
    }

    /**
     * @notice Records an initial loan application along with an oracle-signed risk score and optional borrower consent.
     */
    function recordScoredLoan(
        uint256 loanId,
        bytes32 identityHash,
        bytes32 applicationHash,
        RiskLevel riskLevel,
        bytes32 modelHash,
        uint256 deadline,
        bytes calldata oracleSignature,
        bytes calldata borrowerSignature
    ) external whenNotPaused onlyRole(RECORDER_ROLE) {
        if (loanMetadata[loanId].exists) revert LoanAlreadyExists(loanId);
        if (applicationHash == bytes32(0)) revert EmptyHash();
        if (borrowerRegistry[identityHash].isBlacklisted) revert BorrowerIsBlacklisted(identityHash);

        _verifyOracleScore(loanId, applicationHash, riskLevel, modelHash, deadline, oracleSignature);
        bool consented = _verifyBorrowerConsent(loanId, applicationHash, borrowerSignature);

        LoanSnapshot memory snapshot = LoanSnapshot({
            status: LoanStatus.Submitted,
            applicationHash: applicationHash,
            riskLevel: riskLevel,
            modelHash: modelHash,
            timestamp: block.timestamp,
            actor: msg.sender
        });

        _loanHistory[loanId].push(snapshot);
        loanMetadata[loanId] = LoanMetadata({
            identityHash: identityHash,
            borrowerConsented: consented,
            exists: true
        });

        emit LoanRegistered(loanId, applicationHash, uint8(riskLevel), block.timestamp, msg.sender);
        emit LoanStatusChanged(loanId, LoanStatus.Submitted, LoanStatus.Submitted, applicationHash, msg.sender, block.timestamp);
    }

    // --- LOAN LIFECYCLE TRANSITIONS ---

    /**
     * @notice Transitions loan status through strict allowed lifecycle machine.
     * Updates cross-institution borrower stats automatically.
     */
    function updateLoanStatus(
        uint256 loanId,
        LoanStatus targetStatus,
        bytes32 newApplicationHash
    ) external whenNotPaused {
        if (!hasRole(RECORDER_ROLE, msg.sender) && !hasRole(REVIEWER_ROLE, msg.sender)) {
            revert Unauthorized();
        }
        if (!loanMetadata[loanId].exists) revert LoanNotFound(loanId);
        if (newApplicationHash == bytes32(0)) revert EmptyHash();

        LoanSnapshot[] storage history = _loanHistory[loanId];
        LoanSnapshot storage latest = history[history.length - 1];
        LoanStatus currentStatus = latest.status;

        _validateTransition(loanId, currentStatus, targetStatus);

        LoanSnapshot memory newSnapshot = LoanSnapshot({
            status: targetStatus,
            applicationHash: newApplicationHash,
            riskLevel: latest.riskLevel,
            modelHash: latest.modelHash,
            timestamp: block.timestamp,
            actor: msg.sender
        });
        history.push(newSnapshot);

        // Update cross-institution borrower registry stats
        bytes32 idHash = loanMetadata[loanId].identityHash;
        if (idHash != bytes32(0)) {
            BorrowerStats storage stats = borrowerRegistry[idHash];
            if (targetStatus == LoanStatus.Approved && currentStatus != LoanStatus.Approved) {
                stats.totalLoans++;
                stats.activeLoanCount++;
            } else if (targetStatus == LoanStatus.Disbursed && currentStatus == LoanStatus.Submitted) {
                // If direct approval-to-disbursement
                stats.totalLoans++;
                stats.activeLoanCount++;
            } else if (targetStatus == LoanStatus.Closed && currentStatus != LoanStatus.Closed) {
                if (stats.activeLoanCount > 0) stats.activeLoanCount--;
            } else if (targetStatus == LoanStatus.Defaulted && currentStatus != LoanStatus.Defaulted) {
                if (stats.activeLoanCount > 0) stats.activeLoanCount--;
                stats.defaultCount++;
            }
            emit BorrowerStatsUpdated(idHash, stats.activeLoanCount, stats.totalLoans, stats.defaultCount, stats.isBlacklisted);
        }

        emit LoanStatusChanged(loanId, currentStatus, targetStatus, newApplicationHash, msg.sender, block.timestamp);
    }

    function _validateTransition(uint256 loanId, LoanStatus current, LoanStatus target) internal pure {
        if (current == LoanStatus.Submitted) {
            if (target != LoanStatus.UnderReview && target != LoanStatus.Approved && target != LoanStatus.Rejected) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.UnderReview) {
            if (target != LoanStatus.Approved && target != LoanStatus.Rejected) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.Approved) {
            if (target != LoanStatus.Disbursed && target != LoanStatus.Rejected) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.Disbursed) {
            if (target != LoanStatus.Repaying && target != LoanStatus.Defaulted) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.Repaying) {
            if (target != LoanStatus.Closed && target != LoanStatus.Defaulted) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.Defaulted) {
            if (target != LoanStatus.Closed) {
                revert InvalidStatusTransition(loanId, current, target);
            }
        } else if (current == LoanStatus.Rejected || current == LoanStatus.Closed) {
            // Terminal states
            revert InvalidStatusTransition(loanId, current, target);
        }
    }

    // --- MULTI-SIG APPROVAL ENGINE FOR SENSITIVE ACTIONS ---

    /**
     * @notice Submits or confirms proposal to blacklist/unblacklist a borrower across institutions.
     * Requires 2 distinct approvals from ADMIN_ROLE or REVIEWER_ROLE.
     */
    function confirmBlacklist(bytes32 identityHash, bool isBlacklisted) external whenNotPaused {
        if (!hasRole(ADMIN_ROLE, msg.sender) && !hasRole(REVIEWER_ROLE, msg.sender)) {
            revert Unauthorized();
        }
        bytes32 proposalHash = keccak256(abi.encodePacked("BLACKLIST", identityHash, isBlacklisted));

        if (multiSigExecuted[proposalHash]) revert MultiSigAlreadyExecuted(proposalHash);
        if (multiSigApprovals[proposalHash][msg.sender]) revert MultiSigAlreadyApproved(proposalHash, msg.sender);

        multiSigApprovals[proposalHash][msg.sender] = true;
        uint256 count = ++multiSigApprovalCounts[proposalHash];
        emit BorrowerBlacklistProposed(identityHash, isBlacklisted);

        if (count >= MULTISIG_THRESHOLD) {
            multiSigExecuted[proposalHash] = true;
            borrowerRegistry[identityHash].isBlacklisted = isBlacklisted;
            emit BorrowerBlacklistUpdated(identityHash, isBlacklisted);
            emit BorrowerStatsUpdated(
                identityHash,
                borrowerRegistry[identityHash].activeLoanCount,
                borrowerRegistry[identityHash].totalLoans,
                borrowerRegistry[identityHash].defaultCount,
                isBlacklisted
            );
        }
    }

    /**
     * @notice Submits or confirms proposal to update the Oracle Scoring Signer address.
     * Requires 2 distinct approvals from ADMIN_ROLE or REVIEWER_ROLE.
     */
    function confirmScoringSigner(address newSigner) external whenNotPaused {
        if (!hasRole(ADMIN_ROLE, msg.sender) && !hasRole(REVIEWER_ROLE, msg.sender)) {
            revert Unauthorized();
        }
        if (newSigner == address(0)) revert ZeroAddress();

        bytes32 proposalHash = keccak256(abi.encodePacked("SCORING_SIGNER", newSigner));
        if (multiSigExecuted[proposalHash]) revert MultiSigAlreadyExecuted(proposalHash);
        if (multiSigApprovals[proposalHash][msg.sender]) revert MultiSigAlreadyApproved(proposalHash, msg.sender);

        multiSigApprovals[proposalHash][msg.sender] = true;
        uint256 count = ++multiSigApprovalCounts[proposalHash];
        emit ScoringSignerProposed(newSigner);

        if (count >= MULTISIG_THRESHOLD) {
            multiSigExecuted[proposalHash] = true;
            address oldSigner = scoringSigner;
            scoringSigner = newSigner;
            emit ScoringSignerUpdated(oldSigner, newSigner);
        }
    }

    // --- VIEW & AUDIT FUNCTIONS ---

    function loanExists(uint256 loanId) external view returns (bool) {
        return loanMetadata[loanId].exists;
    }

    function getLoanHistory(uint256 loanId) external view returns (LoanSnapshot[] memory) {
        if (!loanMetadata[loanId].exists) revert LoanNotFound(loanId);
        return _loanHistory[loanId];
    }

    function getLatest(uint256 loanId) external view returns (LoanSnapshot memory) {
        if (!loanMetadata[loanId].exists) revert LoanNotFound(loanId);
        LoanSnapshot[] storage history = _loanHistory[loanId];
        return history[history.length - 1];
    }

    /**
     * @notice Backwards-compatible getLoan returning latest snapshot representation.
     */
    function getLoan(uint256 loanId) external view returns (
        uint256 retLoanId,
        bytes32 applicationHash,
        uint8 riskLevel,
        uint256 timestamp,
        address recordedBy,
        bool exists
    ) {
        if (!loanMetadata[loanId].exists) {
            return (loanId, bytes32(0), 0, 0, address(0), false);
        }
        LoanSnapshot[] storage history = _loanHistory[loanId];
        LoanSnapshot storage latest = history[history.length - 1];
        return (
            loanId,
            latest.applicationHash,
            uint8(latest.riskLevel),
            latest.timestamp,
            latest.actor,
            true
        );
    }

    /**
     * @notice Cryptographic verification of loan application hash against latest anchored snapshot.
     */
    function verifyLoan(uint256 loanId, bytes32 computedHash) external view returns (bool) {
        if (!loanMetadata[loanId].exists) return false;
        LoanSnapshot[] storage history = _loanHistory[loanId];
        return history[history.length - 1].applicationHash == computedHash;
    }

    function checkBorrower(bytes32 identityHash) external view returns (BorrowerStats memory) {
        return borrowerRegistry[identityHash];
    }

    function hasBorrowerConsented(uint256 loanId) external view returns (bool) {
        return loanMetadata[loanId].borrowerConsented;
    }

    function getLoanSnapshotCount(uint256 loanId) external view returns (uint256) {
        if (!loanMetadata[loanId].exists) return 0;
        return _loanHistory[loanId].length;
    }
}
