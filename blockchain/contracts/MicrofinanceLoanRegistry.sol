// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title MicrofinanceLoanRegistry
 * @dev Immutable, tamper-evident audit ledger for microfinance loan applications and fraud risk assessments.
 *
 * IMPORTANT PRIVACY SPECIFICATION:
 * No personally identifiable information (PII) or sensitive financial data is stored on-chain.
 * All borrower names, incomes, credit scores, and raw metrics remain off-chain in PostgreSQL.
 * The blockchain exclusively anchors a deterministic SHA-256 application hash, the categorical risk level,
 * the block timestamp, and the authorized recorder address.
 */
contract MicrofinanceLoanRegistry {
    // Contract Owner (Admin)
    address public owner;

    // Authorized backend service accounts permitted to anchor audit records
    mapping(address => bool) public authorizedRecorders;

    // Loan Audit Record Representation
    struct LoanRecord {
        uint256 loanId;
        bytes32 applicationHash; // 32-byte deterministic SHA-256 hash of canonical application state
        uint8 riskLevel;        // 0 = LOW, 1 = MEDIUM, 2 = HIGH
        uint256 timestamp;      // Block timestamp of record anchoring
        address recordedBy;     // Address of the recorder submitting the transaction
        bool exists;            // Existence flag ensuring immutability
    }

    // Mapping from off-chain loanId to on-chain LoanRecord
    mapping(uint256 => LoanRecord) private loans;

    // Audit Event emitted upon successful registration
    event LoanRegistered(
        uint256 indexed loanId,
        bytes32 applicationHash,
        uint8 riskLevel,
        uint256 timestamp,
        address recordedBy
    );

    // Event emitted when recorder authorization status is updated
    event RecorderAuthorized(address indexed recorder, bool status);

    modifier onlyOwner() {
        require(msg.sender == owner, "MicrofinanceLoanRegistry: Only owner can execute");
        _;
    }

    modifier onlyAuthorized() {
        require(
            msg.sender == owner || authorizedRecorders[msg.sender],
            "MicrofinanceLoanRegistry: Caller is not authorized to register audit records"
        );
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedRecorders[msg.sender] = true;
        emit RecorderAuthorized(msg.sender, true);
    }

    /**
     * @notice Grants or revokes audit recording permissions for a backend address
     * @param recorder Address of backend service account
     * @param status True to authorize, false to revoke
     */
    function setAuthorizedRecorder(address recorder, bool status) external onlyOwner {
        require(recorder != address(0), "MicrofinanceLoanRegistry: Invalid address");
        authorizedRecorders[recorder] = status;
        emit RecorderAuthorized(recorder, status);
    }

    /**
     * @notice Registers an immutable loan audit reference and fraud risk tier on-chain
     * @dev Enforces strict immutability. Cannot overwrite or arbitrarily alter existing records.
     * @param loanId Off-chain unique loan identifier
     * @param applicationHash Deterministic 32-byte SHA-256 hash of canonical application state
     * @param riskLevel Categorical evaluation tier (0 = LOW, 1 = MEDIUM, 2 = HIGH)
     */
    function registerLoan(
        uint256 loanId,
        bytes32 applicationHash,
        uint8 riskLevel
    ) external onlyAuthorized {
        require(!loans[loanId].exists, "MicrofinanceLoanRegistry: Loan ID already registered on blockchain");
        require(applicationHash != bytes32(0), "MicrofinanceLoanRegistry: Application hash cannot be empty");
        require(riskLevel <= 2, "MicrofinanceLoanRegistry: Invalid risk level (0=LOW, 1=MEDIUM, 2=HIGH)");

        loans[loanId] = LoanRecord({
            loanId: loanId,
            applicationHash: applicationHash,
            riskLevel: riskLevel,
            timestamp: block.timestamp,
            recordedBy: msg.sender,
            exists: true
        });

        emit LoanRegistered(loanId, applicationHash, riskLevel, block.timestamp, msg.sender);
    }

    /**
     * @notice Retrieves stored audit reference information for a given loan ID
     * @param loanId Off-chain unique loan identifier
     * @return loanId The unique loan ID
     * @return applicationHash The 32-byte cryptographic hash anchored on-chain
     * @return riskLevel The risk classification tier (0=LOW, 1=MEDIUM, 2=HIGH)
     * @return timestamp The block timestamp when the record was anchored
     * @return recordedBy The address of the authorized entity that submitted the record
     * @return exists Boolean flag indicating whether the record exists
     */
    function getLoan(uint256 loanId)
        external
        view
        returns (
            uint256,
            bytes32,
            uint8,
            uint256,
            address,
            bool
        )
    {
        require(loans[loanId].exists, "MicrofinanceLoanRegistry: Loan record does not exist on blockchain");
        LoanRecord memory rec = loans[loanId];
        return (
            rec.loanId,
            rec.applicationHash,
            rec.riskLevel,
            rec.timestamp,
            rec.recordedBy,
            rec.exists
        );
    }

    /**
     * @notice Verifies whether a supplied application hash matches the immutable on-chain record
     * @param loanId Off-chain unique loan identifier
     * @param applicationHash Cryptographic hash recomputed from current off-chain application state
     * @return True if the hash matches the on-chain record exactly, false otherwise
     */
    function verifyLoan(uint256 loanId, bytes32 applicationHash) external view returns (bool) {
        if (!loans[loanId].exists) {
            return false;
        }
        return loans[loanId].applicationHash == applicationHash;
    }

    /**
     * @notice Checks whether a loan ID has already been recorded on-chain
     * @param loanId Off-chain unique loan identifier
     * @return True if record exists, false otherwise
     */
    function loanExists(uint256 loanId) external view returns (bool) {
        return loans[loanId].exists;
    }
}
