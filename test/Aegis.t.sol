// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import "@reactive/src/interfaces/IReactive.sol";
import "@reactive/src/interfaces/IPayable.sol";
import "../src/AegisOracle.sol";
import "../src/AegisReactive.sol";
import "../src/AegisVault.sol";
import "./MockSystem.sol";

/// @dev Minimal cheatcode interface (avoids a forge-std dependency).
interface VmLite {
    function etch(address target, bytes calldata newRuntimeBytecode) external;
    function prank(address msgSender) external;
    function expectRevert() external;
}

contract AegisTest {
    VmLite internal constant vm = VmLite(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);
    address internal constant SYSTEM_ADDR = 0x8888888888888888888888888888888888888888;
    uint256 internal constant INFERENCE_TOPIC0 =
        uint256(keccak256("InferencePosted(uint256,address,uint8,uint8,string)"));

    MockSystem internal mockSystem;
    MockProxy internal mockProxy;
    AegisOracle internal oracle;
    AegisReactive internal reactive;
    AegisVault internal vault;

    function setUp() public {
        // Place the mock system contract where AbstractReactive expects it.
        MockSystem impl = new MockSystem();
        vm.etch(SYSTEM_ADDR, address(impl).code);
        mockSystem = MockSystem(payable(SYSTEM_ADDR));

        mockProxy = new MockProxy();
        oracle = new AegisOracle();
        reactive = new AegisReactive{ value: 1 ether }(address(oracle));
        vault = new AegisVault{ value: 1 ether }(IPayable(payable(address(mockProxy))), address(reactive));
        reactive.setVault(address(vault));
    }

    // --- tiny assertion helpers ---
    function assertEq(uint256 a, uint256 b) internal pure {
        require(a == b, "assertEq(uint) failed");
    }
    function assertEq(address a, address b) internal pure {
        require(a == b, "assertEq(address) failed");
    }
    function assertEq(bytes4 a, bytes4 b) internal pure {
        require(a == b, "assertEq(bytes4) failed");
    }
    function assertTrue(bool c) internal pure {
        require(c, "assertTrue failed");
    }

    function _log(uint8 verdict, uint8 confidence) internal view returns (IReactive.LogRecord memory log_) {
        log_.chainId = 11155111;
        log_.contractAddress = address(oracle);
        log_.topic0 = INFERENCE_TOPIC0;
        log_.topic1 = 1; // inferenceId
        log_.topic2 = uint256(uint160(address(this))); // agent
        log_.data = abi.encode(verdict, confidence, string("test reason"));
        log_.opCode = 3;
    }

    function test_SubscribesOnDeploy() public view {
        assertEq(mockSystem.subscribeCalls(), 1);
    }

    function test_RiskVerdictRequestsCallback() public {
        vm.prank(SYSTEM_ADDR);
        reactive.react(_log(1, 85));

        assertEq(reactive.reactionCount(), 1);
        assertEq(mockSystem.callbackRequests(), 1);
        assertEq(mockSystem.lastChainId(), 11155111);
        assertEq(mockSystem.lastRecipient(), address(vault));
        assertEq(mockSystem.lastGasLimit(), 1_000_000);

        // Payload must be protect(address,uint256,uint256) with a zero placeholder sender.
        bytes memory payload = mockSystem.lastPayload();
        bytes4 selector;
        address placeholder;
        uint256 inferenceId;
        uint256 confidence;
        assembly {
            selector := mload(add(payload, 32))
            placeholder := mload(add(payload, 36))
            inferenceId := mload(add(payload, 68))
            confidence := mload(add(payload, 100))
        }
        assertEq(selector, bytes4(keccak256("protect(address,uint256,uint256)")));
        assertEq(placeholder, address(0));
        assertEq(inferenceId, 1);
        assertEq(confidence, 85);
    }

    function test_CallbackDeliveryProtectsVault() public {
        // Simulate the proxy delivering the callback: msg.sender = proxy,
        // first argument = the reactive contract's address (injected by the network).
        vm.prank(address(mockProxy));
        vault.protect(address(reactive), 1, 85);

        assertTrue(vault.protectedMode());
        assertEq(vault.lastInferenceId(), 1);
        assertEq(vault.lastConfidence(), 85);
        assertEq(vault.protectionCount(), 1);
    }

    function test_HoldVerdictDoesNothing() public {
        vm.prank(SYSTEM_ADDR);
        reactive.react(_log(0, 99));
        assertEq(reactive.reactionCount(), 0);
        assertEq(mockSystem.callbackRequests(), 0);
    }

    function test_LowConfidenceDoesNothing() public {
        vm.prank(SYSTEM_ADDR);
        reactive.react(_log(1, 50));
        assertEq(reactive.reactionCount(), 0);
        assertEq(mockSystem.callbackRequests(), 0);
    }

    function test_ReactRejectsNonSystemCaller() public {
        vm.expectRevert();
        reactive.react(_log(1, 85));
    }

    function test_ProtectRejectsDirectCall() public {
        vm.expectRevert();
        vault.protect(address(reactive), 1, 85);
    }

    function test_OraclePostInference() public {
        oracle.postInference(1, 88, "volatility spike");
        assertEq(oracle.inferenceCount(), 1);
        assertEq(oracle.latestVerdict(), 1);
        assertEq(oracle.latestConfidence(), 88);
    }
}
