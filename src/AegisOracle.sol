// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @title Aegis Oracle – AI inference board
/// @notice Authorized AI agent can publish risk verdicts for downstream reactive contracts.
contract AegisOracle {
    /// @dev Contract owner (deployer) – also the initial AI agent.
    address public owner;
    /// @dev Authorized AI agent that may post inferences.
    address public agent;

    uint256 public inferenceCount;
    uint8 public latestVerdict;
    uint8 public latestConfidence;
    string public latestReason;
    uint256 public lastInferenceAt;

    /// @dev Emitted when a new inference is posted.
    event InferencePosted(
        uint256 indexed inferenceId,
        address indexed agent,
        uint8 verdict,
        uint8 confidence,
        string reason
    );

    /// @dev Sets `owner` and `agent` to the deployer.
    constructor() {
        owner = msg.sender;
        agent = msg.sender;
    }

    /// @notice Change the authorized AI agent.
    /// @param _agent New agent address.
    function setAgent(address _agent) external {
        require(msg.sender == owner, "Only owner");
        require(_agent != address(0), "Zero address");
        agent = _agent;
    }

    /// @notice Post a new inference.
    /// @param verdict 0 = HOLD, 1 = RISK.
    /// @param confidence Confidence percentage (0-100).
    /// @param reason Human-readable explanation.
    function postInference(
        uint8 verdict,
        uint8 confidence,
        string calldata reason
    ) external {
        require(msg.sender == agent, "Only agent");
        require(verdict <= 1, "Invalid verdict");
        require(confidence <= 100, "Invalid confidence");

        inferenceCount += 1;
        latestVerdict = verdict;
        latestConfidence = confidence;
        latestReason = reason;
        lastInferenceAt = block.timestamp;

        emit InferencePosted(inferenceCount, msg.sender, verdict, confidence, reason);
    }
}
