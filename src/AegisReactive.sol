// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import "@reactive/src/base/AbstractReactive.sol";
import "@reactive/src/interfaces/ISystemContract.sol";

/// @title Aegis Reactive – reacts to high-risk inferences from AegisOracle
/// @notice Subscribes to the Oracle on Sepolia and triggers a callback to a vault when conditions are met.
contract AegisReactive is AbstractReactive {
    uint256 public constant SEPOLIA_CHAIN_ID = 11155111;
    uint64 public constant CALLBACK_GAS_LIMIT = 1_000_000;

    address public immutable oracle;
    address public owner;
    address public vault; // set by owner
    uint8 public confidenceThreshold = 70;
    uint256 public reactionCount;

    event VaultSet(address vault);
    event ReactionTriggered(uint256 indexed inferenceId, uint8 confidence);

    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner");
        _;
    }

    /// @dev Deploys the contract, subscribes to the Oracle's InferencePosted event.
    /// @param oracle_ Address of the AegisOracle on Sepolia.
    constructor(address oracle_) payable {
        owner = msg.sender;
        oracle = oracle_;

        uint256 topic0 = uint256(
            keccak256(
                "InferencePosted(uint256,address,uint8,uint8,string)"
            )
        );

        SYSTEM.subscribe(
            SEPOLIA_CHAIN_ID,
            oracle_,
            topic0,
            REACTIVE_IGNORE,
            REACTIVE_IGNORE,
            REACTIVE_IGNORE
        );
    }

    /// @notice Set the vault that will receive callbacks.
    /// @param vault_ Address of the vault contract.
    function setVault(address vault_) external onlyOwner {
        require(vault_ != address(0), "Zero address");
        vault = vault_;
        emit VaultSet(vault_);
    }

    /// @notice Update the confidence threshold.
    /// @param _threshold New threshold (0-100).
    function setThreshold(uint8 _threshold) external onlyOwner {
        require(_threshold <= 100, "Invalid threshold");
        confidenceThreshold = _threshold;
    }

    /// @dev Reacts to logs emitted by the subscribed Oracle.
    /// @param log_ Log record supplied by the Reactive system.
    function react(LogRecord memory log_) external override onlySystem {
        uint256 expectedTopic0 = uint256(
            keccak256(
                "InferencePosted(uint256,address,uint8,uint8,string)"
            )
        );

        if (log_.topic0 != expectedTopic0) {
            return; // not the event we care about
        }

        // Decode the non-indexed event data: (uint8 verdict, uint8 confidence, string reason)
        (uint8 verdict, uint8 confidence, ) = abi.decode(
            log_.data,
            (uint8, uint8, string)
        );

        if (verdict != 1) {
            return; // not a risk verdict
        }
        if (confidence < confidenceThreshold) {
            return; // confidence too low
        }
        if (vault == address(0)) {
            return; // no vault configured
        }

        uint256 inferenceId = log_.topic1;

        reactionCount += 1;
        emit ReactionTriggered(inferenceId, confidence);

        // Build payload: protect(address(0), inferenceId, confidence).
        // The first argument is a placeholder – the network replaces it with
        // this contract's address so the vault can authenticate the sender.
        bytes memory payload = abi.encodeWithSignature(
            "protect(address,uint256,uint256)",
            address(0),
            inferenceId,
            uint256(confidence)
        );

        ISystemContract.CallbackConfiguration_V_1_0 memory cfg = ISystemContract
            .CallbackConfiguration_V_1_0({
                chainId: SEPOLIA_CHAIN_ID,
                recipient: vault,
                gasLimit: CALLBACK_GAS_LIMIT,
                payload: payload
            });

        SYSTEM.requestCallbackV_1_0(cfg);
    }

    /// @notice Allows anyone to settle outstanding debt from the contract's own balance.
    function coverDebt() external {
        _coverDebt();
    }
}
